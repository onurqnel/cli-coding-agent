from app import skills


def make_skill(root, name, body, frontmatter=None):
    folder = root / ".claude" / "skills" / name
    folder.mkdir(parents=True)
    if frontmatter is None:
        frontmatter = f"name: {name}\ndescription: The {name} skill\n"
    (folder / "SKILL.md").write_text(f"---\n{frontmatter}---\n{body}\n")
    return folder


def test_arguments_is_all_args_joined():
    assert skills.substitute_args("go $ARGUMENTS", ["a", "b"]) == "go a b"


def test_positional_args():
    assert skills.substitute_args("$0 then $1", ["a", "b"]) == "a then b"


def test_indexed_arguments_are_not_eaten_by_plain_arguments():
    assert skills.substitute_args("$ARGUMENTS[1] $ARGUMENTS[0]", ["a", "b"]) == "b a"


def test_missing_args_become_empty():
    assert skills.substitute_args("[$0][$1][$ARGUMENTS[2]]", ["a"]) == "[a][][]"


def test_dollar_ten_is_not_dollar_one_followed_by_zero():
    args = [""] * 11
    args[1] = "one"
    args[10] = "ten"
    # Replacing $1 first would turn $10 into "one0".
    assert skills.substitute_args("$10 $1", args) == "ten one"


def test_no_upper_limit_on_positions():
    args = [""] * 101
    args[100] = "hundred"
    assert skills.substitute_args("$100", args) == "hundred"


def test_values_are_not_substituted_again():
    assert skills.substitute_args("$0 $1", ["$1", "b"]) == "$1 b"


def test_chained_skills_share_the_arguments(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    make_skill(tmp_path, "apple", "Apple got $ARGUMENTS")
    make_skill(tmp_path, "grape", "Grape got $0")

    bodies = skills.expand_skills("/apple /grape 4127 x")

    assert len(bodies) == 2
    assert bodies[0].endswith("Apple got 4127 x")
    assert bodies[1].endswith("Grape got 4127")


def test_first_word_that_is_not_a_skill_starts_the_arguments(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    make_skill(tmp_path, "apple", "Apple got $ARGUMENTS")
    make_skill(tmp_path, "grape", "Grape got $ARGUMENTS")

    bodies = skills.expand_skills("/apple hello /grape")

    assert len(bodies) == 1
    assert bodies[0].endswith("Apple got hello /grape")


def test_prompt_without_a_skill_expands_to_nothing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    make_skill(tmp_path, "apple", "Apple")

    assert skills.expand_skills("fix the bug") == []
    assert skills.expand_skills("/nope fix the bug") == []
    assert skills.expand_skills("/ apple") == []


def test_skill_without_frontmatter_is_not_expanded(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / ".claude" / "skills" / "no-frontmatter"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("Just instructions\n")

    assert skills.expand_skills("/no-frontmatter fix it") == []


def test_body_starts_with_the_skill_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    make_skill(tmp_path, "apple", "Run scripts/check.sh")

    [body] = skills.expand_skills("/apple")

    assert body == (
        "Skill: apple (located at .claude/skills/apple)\n"
        "Paths in the instructions below are relative to that folder.\n\n"
        "Run scripts/check.sh"
    )


def test_list_skills_without_a_skills_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert skills.list_skills() == []


def test_list_skills_skips_broken_entries_and_warns(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    make_skill(tmp_path, "good", "body")
    skills_dir = tmp_path / ".claude" / "skills"
    (skills_dir / "notes.txt").write_text("not a skill")
    (skills_dir / "empty").mkdir()
    (skills_dir / "no-frontmatter").mkdir()
    (skills_dir / "no-frontmatter" / "SKILL.md").write_text("Just instructions\n")
    make_skill(tmp_path, "bad-yaml", "body", frontmatter="name: [unclosed\n")
    make_skill(tmp_path, "no-description", "body", frontmatter="name: no-description\n")

    assert skills.list_skills() == ["- good: The good skill"]

    warnings = capsys.readouterr().err.splitlines()
    assert len(warnings) == 5
    for name in ["notes.txt", "empty", "no-frontmatter", "bad-yaml", "no-description"]:
        assert any(f"skills/{name}:" in line for line in warnings), name
