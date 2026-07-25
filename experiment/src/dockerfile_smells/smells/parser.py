import re

class Instruction:
    def __init__(self, name, args, line_number):
        self.name = name.upper().strip()
        self.args = args.strip()
        self.line_number = line_number

    def __repr__(self):
        return f"Instruction({self.name}, args='{self.args}', line={self.line_number})"

class Stage:
    def __init__(self, base_image, name=None, index=0):
        self.base_image = base_image.strip()
        self.name = name.strip() if name else None
        self.index = index
        self.instructions = []

    def __repr__(self):
        return f"Stage({self.index}, base='{self.base_image}', name='{self.name}', inst_count={len(self.instructions)})"

_COMMAND_RE = re.compile(r"^([A-Za-z]+)\s+(.*)$", re.DOTALL)
_FROM_AS_RE = re.compile(r"\s+[Aa][Ss]\s+([A-Za-z0-9_\-\.]+)")

def _build_logical_lines(content):
    """
    Folds physical lines into logical instructions.
    Mirrors Docker's reader semantics:
    - full comment lines are stripped, including inside continuations
    - empty continuation lines are skipped (deprecated but tolerated by Docker)
    - trailing whitespace after a continuation backslash is tolerated
    - an unterminated continuation at EOF still yields the pending instruction
    """
    logical_lines = []
    current_line = ""
    start_line_num = 0

    for i, line in enumerate(content.splitlines(), 1):
        stripped = line.strip()

        if not current_line:
            # Outside a continuation: skip blank lines and comments
            if not stripped or stripped.startswith("#"):
                continue
            start_line_num = i
        else:
            # Inside a continuation: Docker strips comment lines and skips
            # empty continuation lines without terminating the instruction
            if not stripped or stripped.startswith("#"):
                continue

        if stripped.endswith("\\"):
            # Continuation: drop the backslash (tolerate trailing whitespace after it)
            current_line += line.rstrip()[:-1] + "\n"
        else:
            current_line += line
            logical_lines.append((current_line, start_line_num))
            current_line = ""

    # EOF while still inside a continuation: flush the pending instruction
    if current_line:
        logical_lines.append((current_line, start_line_num))

    return logical_lines

def _extract_from_parts(cmd_args):
    """
    Extracts (base_image, stage_name) from FROM arguments, skipping flag
    tokens such as --platform=... and honoring 'AS <name>' stage naming.
    """
    from_args = cmd_args.strip()
    as_match = _FROM_AS_RE.search(from_args)
    stage_name = as_match.group(1) if as_match else None

    base_image = ""
    for token in from_args.split():
        if token.startswith("--"):
            continue  # e.g. --platform=linux/amd64
        base_image = token
        break

    return base_image, stage_name

def parse_dockerfile(content):
    """
    Parses raw Dockerfile string into a list of Stages, each containing Instructions.
    Handles continuation lines ending with '\\', strips comment lines (also inside
    continuations), and preserves instructions that appear before the first FROM
    (e.g. global ARG) by attaching them to the first stage.
    """
    logical_lines = _build_logical_lines(content)

    stages = []
    preamble = []  # Instructions before the first FROM (valid Docker: ARG)
    current_stage = None
    stage_index = 0

    for line_text, line_num in logical_lines:
        clean_text = line_text.strip()

        match = _COMMAND_RE.match(clean_text)
        if not match:
            # Single-word command (e.g. a bare 'ENV'); parseable but argument-less
            cmd_name = clean_text.upper()
            cmd_args = ""
        else:
            cmd_name = match.group(1).upper()
            cmd_args = match.group(2)

        inst = Instruction(cmd_name, cmd_args, line_num)

        if cmd_name == "FROM":
            base_image, stage_name = _extract_from_parts(cmd_args)
            current_stage = Stage(base_image, stage_name, stage_index)
            if stage_index == 0 and preamble:
                # Global-scope instructions become visible to the first stage
                current_stage.instructions.extend(preamble)
                preamble = []
            stages.append(current_stage)
            stage_index += 1

        if current_stage is not None:
            current_stage.instructions.append(inst)
        else:
            preamble.append(inst)

    return stages
