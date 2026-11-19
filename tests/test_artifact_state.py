from vagent.render.components import ArtifactState, SemanticFlow


def test_artifact_state_preserves_identity_forms_and_transitions():
    state = ArtifactState(
        identity="same document",
        initial_form={"layout": "single_column", "columns": 1},
        target_form={"layout": "balanced_split", "columns": 2},
        transitions=[{"at": 0.0, "state": "draft"}, {"at": 1.0, "state": "improved"}],
    )
    flow = SemanticFlow(
        intent="iteration_loop", entities=["work", "structure"],
        relations=["structure improves"], states=[{"state": "draft"}, {"state": "improved"}],
        labels=["draft", "revision"], artifact_state=state,
    )
    assert flow.artifact_state.identity == "same document"
    assert flow.artifact_state.initial_form["columns"] != flow.artifact_state.target_form["columns"]


def test_existing_semantic_flow_without_artifact_state_remains_valid():
    flow = SemanticFlow(
        intent="iteration_loop", entities=["work", "revision"],
        relations=["attempt feeds revision"], states=[{"state": "draft"}, {"state": "revised"}],
        labels=["draft", "revision"],
    )
    assert flow.artifact_state is None
