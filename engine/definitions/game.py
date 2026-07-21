from engine.definitions.action import ActionDefinition
from engine.definitions.phase import PhaseDefinition
from engine.definitions.turn import TurnDefinition


class GameDefinition:
    """Level 1: the complete game definition."""

    game_id: str = ""
    name: str = ""
    description: str = ""
    min_players: int = 1
    max_players: int = 10
    initial_phase_id: str = "lobby"
    auto_join_host: bool = True

    def setup_game(self, ctx) -> None:
        pass

    def setup_player(self, ctx, player) -> None:
        pass

    def phases(self) -> list[PhaseDefinition]:
        return []

    def turns(self) -> list[TurnDefinition]:
        return []

    def actions(self) -> list[ActionDefinition]:
        return []

    def after_action(self, ctx, action: ActionDefinition, result) -> None:
        pass

    def graph_definition(self):
        """Return an optional hybrid GameGraphDefinition.

        The graph owns declarative flow and debugger metadata while complex
        rules may stay in normal Python classes/functions.
        """
        return None

    def graph_view(self) -> dict | None:
        graph = self.graph_definition()
        return graph.to_dict(self) if graph is not None else None

    def render_public_state(self, state) -> str:
        return f"{self.name}\\nPhase: {state.phase_id}"


    def build_player_view(self, state, viewer_user_id: int, controls, messages, events=None) -> dict:
        """Return a privacy-safe, adapter-neutral view for one player."""
        from engine.presentation import build_base_player_view

        return build_base_player_view(
            state=state,
            game_id=self.game_id,
            game_name=self.name,
            viewer_user_id=viewer_user_id,
            phase_title=state.phase_id,
            phase_subtitle="",
            theme={"variant": "default"},
            controls=controls,
            messages=messages,
            events=events or [],
            components=[],
        )

    def unavailable_action_reason(self, state, user_id: int, action_id: str) -> str | None:
        return None

    def migrate_state(self, state) -> bool:
        """Upgrade a persisted GameState to the current game definition.

        Return True when the state was changed and should be saved again. Games
        can override this to repair old component placement, add new variables,
        or normalize data after an engine/game update.
        """
        return False

    def get_phase(self, phase_id: str) -> PhaseDefinition:
        phases = {phase.id: phase for phase in self.phases()}
        return phases[phase_id]

    def get_turn(self, turn_id: str | None) -> TurnDefinition | None:
        if turn_id is None:
            return None
        turns = {turn.id: turn for turn in self.turns()}
        return turns.get(turn_id)

    def get_action(self, action_id: str) -> ActionDefinition | None:
        actions = {action.id: action for action in self.actions()}
        return actions.get(action_id)
