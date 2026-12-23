from cs2grind.logparser import LogAction, LogKill, LogStatus, LogTailer, parse_line

RICH = ('"Me<3><[U:1:123]><CT>" [698 2222 -69] killed "Bob<4><BOT><TERRORIST>" [1 2 3] '
        'with "awp" (noscope throughsmoke headshot attackerblind penetrated)')


def test_rich_line_with_all_flags():
    for prefix in ("", "L 12/23/2026 - 17:00:01: ", "12/23 17:00:01 ", "12/23/2026 - 17:00:01.123 - "):
        kill = parse_line(prefix + RICH)
        assert isinstance(kill, LogKill) and kill.rich and kill.headshot
        assert kill.flags == {"noscope", "smoke", "blind", "penetrated"}
        assert kill.attacker.steamid == "76561197960265851" and kill.attacker.team == "CT"
        assert kill.victim.team == "T" and kill.weapon == "awp"


def test_simple_line():
    kill = parse_line("Me killed Bob with inferno.")
    assert (kill.attacker.name, kill.victim.name, kill.weapon, kill.rich) == ("Me", "Bob", "inferno", False)


def test_chat_cannot_fake_kills():
    assert parse_line("12/23 17:00:01  [ALL] Bob: Me killed Eve with awp") is None
    assert parse_line("[ALL] Bob: " + RICH) is None


def test_bomb_actions():
    action = parse_line('"Me<3><[U:1:123]><CT>" triggered "Defused_The_Bomb"')
    assert isinstance(action, LogAction) and action.action == "defuse"
    assert parse_line('"Me<3><[U:1:123]><CT>" triggered "Got_The_Bomb"') is None


def test_tailer_skips_old_reads_split_lines_and_survives_truncation(tmp_path):
    path, seen = tmp_path / "console.log", []
    path.write_text("Me killed Old with awp.\n")
    tailer = LogTailer(lambda: path, seen.append)
    tailer.poll_once()
    assert seen == [LogStatus(True)]
    with path.open("a") as f:
        f.write("Me killed Bob wi")
    tailer.poll_once()
    with path.open("a") as f:
        f.write("th ak47.\r\n")
    tailer.poll_once()
    assert seen[-1].victim.name == "Bob" and len(seen) == 2
    path.write_text("Me killed New with awp.\n")
    tailer.poll_once()
    assert seen[-1].victim.name == "New"


def test_tailer_reads_new_file_from_start(tmp_path):
    path, seen = tmp_path / "console.log", []
    tailer = LogTailer(lambda: path, seen.append)
    tailer.poll_once()
    path.write_text("Me killed Bob with awp.\n")
    tailer.poll_once()
    assert isinstance(seen[-1], LogKill)
