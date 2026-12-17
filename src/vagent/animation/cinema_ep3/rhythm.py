"""Shot functions, compiled with the camera clock and original score."""

from ..cinema_v31.cues import compile_shots


def cue_sheet(board, sound):
    phases = """
        setup action hold setup
        anticipation action surprise reaction double_take reaction
        setup action anticipation action action hold
        surprise action surprise action action hold
        action hold surprise action payoff
        anticipation action hold double_take
        reaction hold reaction payoff payoff
        setup action surprise reaction action hold payoff double_take
    """.split()
    return compile_shots(board, phases, sound["cues"], sound["sample_rate"])
