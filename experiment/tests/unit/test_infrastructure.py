import pytest

from dockerfile_smells.fixtures.generate_fixtures import get_locked_source_commit

# Regression (B20): generate_fixtures used to hardcode the upstream source
# commit, allowing fixture provenance to silently disagree with the lock file.
def test_locked_source_commit_read_from_lock(tmp_path):
    lock_dir = tmp_path / "experiment" / "config"
    lock_dir.mkdir(parents=True)
    (lock_dir / "source.lock.yaml").write_text("commit: abc123def\n", encoding="utf-8")

    assert get_locked_source_commit(tmp_path) == "abc123def"

def test_locked_source_commit_missing_lock_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        get_locked_source_commit(tmp_path)

def test_locked_source_commit_malformed_lock_raises(tmp_path):
    lock_dir = tmp_path / "experiment" / "config"
    lock_dir.mkdir(parents=True)
    (lock_dir / "source.lock.yaml").write_text("no_commit_key: true\n", encoding="utf-8")

    with pytest.raises(ValueError):
        get_locked_source_commit(tmp_path)
