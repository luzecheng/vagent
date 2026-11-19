# Scene logic contract

`robot2/review/scene_plan.json` is the executable story contract between
storyboard and Robot beats. It is deliberately separate from `visual` prose:
the prose can explain atmosphere, while this file must state who does what to
which object and what remains true in the next shot.

## Core vocabulary

```json
{
  "version": 1,
  "status": "locked",
  "actors": {"ben": {"role": "boy"}, "girl": {"role": "girl"}},
  "objects": {"stick": {"kind": "tool"}},
  "shots": [{
    "id": 4,
    "location": "rock_pool",
    "actors": {
      "girl": {
        "relation": "ahead_of",
        "relative_to": "ben",
        "action": "push",
        "held_prop": "stick",
        "moving": false
      }
    },
    "objects": {
      "stick": {"state": "in_hand", "owner": "girl", "before": "on_ground"}
    },
    "events": [
      {"actor": "girl", "action": "pick_up", "object": "stick"}
    ],
    "continuity": {}
  }]
}
```

- `actors`: named participants, not decorative props.
- `objects`: things that can change state or ownership.
- `events`: the causal action; `actor` is always a declared participant.
- `objects.owner`: who actually holds or controls the object.
- `continuity`: cross-shot invariants such as `move_together`.
- `status: locked`: required before semantic errors block rendering. A generated
  `needs_review` skeleton is advisory and contains no invented story meaning.

The pre-render checker validates references, object ownership, actor position,
movement, and the executable `ACTORS`/`BEATS` configuration. This catches the
common failures where a speaking character is absent, the wrong character
holds a prop, a character is placed behind someone who must be ahead, or only
one member of a pair is animated.
