"""Procedural 3D animation on Apple Metal. Projects contain data, never executable code."""

FORMAT = "vagent.metal/1"


def selected(board):
    return isinstance(board, dict) and board.get("format") == FORMAT

