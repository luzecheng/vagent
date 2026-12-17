"""Inspect the changing leader, the pause, and the two pre-flash exposures."""

from ..cinema_v31.cues import compile_shots


def cue_sheet(board, sound):
    phases = """
        setup action action anticipation surprise
        payoff action surprise payoff action
        reaction surprise setup action anticipation
        action reaction action reaction action
        anticipation reaction surprise action reaction
        hold double_take action reaction payoff
        action reaction anticipation action hold
        payoff reaction setup action hold
        surprise reaction action payoff double_take
    """.split()
    return compile_shots(board, phases, sound["cues"], sound["sample_rate"])


def step_at(frame, preview):
    return 3 if preview and frame < 1176 else 1
