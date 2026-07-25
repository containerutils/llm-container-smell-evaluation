from dockerfile_smells.smells.parser import parse_dockerfile

# Regression: Docker strips full comment lines inside continuations. The old
# parser terminated the logical line at the comment, splitting the RUN
# instruction and producing false positives in RUN-based detectors (e.g. S07).
def test_comment_inside_continuation_stays_in_same_instruction():
    df = (
        "FROM ubuntu:22.04\n"
        "RUN apt-get update \\\n"
        "    # install runtime deps\n"
        "    && apt-get install -y git \\\n"
        "    && rm -rf /var/lib/apt/lists/*\n"
    )
    stages = parse_dockerfile(df)
    assert len(stages) == 1
    run_insts = [i for i in stages[0].instructions if i.name == "RUN"]
    assert len(run_insts) == 1, "comment inside continuation must not split the RUN"
    assert "rm -rf /var/lib/apt/lists/*" in run_insts[0].args

# Regression: trailing whitespace after the continuation backslash used to
# strip the wrong character, leaving the backslash embedded in the args.
def test_trailing_whitespace_after_continuation_backslash():
    df = "FROM alpine:3.20\nRUN echo a \\   \n    && echo b\n"
    stages = parse_dockerfile(df)
    run_insts = [i for i in stages[0].instructions if i.name == "RUN"]
    assert len(run_insts) == 1
    assert "&& echo b" in run_insts[0].args
    assert "\\" not in run_insts[0].args

# Regression: an unterminated continuation at EOF silently dropped the
# pending instruction.
def test_unterminated_continuation_at_eof_not_dropped():
    df = 'FROM alpine:3.20\nCMD ["sh"] \\'
    stages = parse_dockerfile(df)
    names = [i.name for i in stages[0].instructions]
    assert "CMD" in names

# Regression: instructions before the first FROM (valid Docker: global ARG)
# were silently discarded, hiding them from the ARG/ENV detectors.
def test_pre_from_arg_attached_to_first_stage():
    df = 'ARG APP_VERSION=1.0\nFROM alpine:3.20\nCMD ["sh"]\n'
    stages = parse_dockerfile(df)
    assert stages[0].instructions[0].name == "ARG"
    assert stages[0].instructions[0].args == "APP_VERSION=1.0"

# Regression: 'FROM --platform=... image' used to yield the flag token as the
# base image, corrupting S01/S13 classification.
def test_from_platform_flag_skipped():
    df = 'FROM --platform=linux/amd64 node:22-slim AS base\nCMD ["node"]\n'
    stages = parse_dockerfile(df)
    assert stages[0].base_image == "node:22-slim"
    assert stages[0].name == "base"

# Regression: start line numbers were stale when blank/comment lines preceded
# an instruction.
def test_instruction_start_line_numbers():
    df = "FROM alpine:3.20\n\n# a comment\nRUN echo hi\n"
    stages = parse_dockerfile(df)
    run_inst = [i for i in stages[0].instructions if i.name == "RUN"][0]
    assert run_inst.line_number == 4
