# English terminal debug runner

Some Windows terminals do not render Persian/Arabic RTL text correctly. `tools/debug_play.py` now uses English terminal output and hides RTL strings in trace/result messages so the terminal does not show reversed Persian text.

## Run Simple Race

```powershell
python tools/debug_play.py --game simple_race --players 3 --seed 7
```

Try:

```text
joinall
start
actions all
do 1 roll_dice
do 2 roll_dice
trace 40
```

## Run Mafia Basic

```powershell
python tools/debug_play.py --game mafia_basic --players 5 --seed 1
```

Try:

```text
joinall
start
roles
actions all
options 1 choose_kill_target
do 1 choose_kill_target target_player=3
```

## Notes

The Telegram UI can still stay Persian. This runner is only for terminal debugging and learning the engine flow.

The trace still shows the important engine path:

```text
GameRuntime.perform_action
GameRuntime._validate_action
Turn.action_ids_for
Action.execute
Operation.execute
Turn.after_action
Phase.after_action
Game.after_action
```
