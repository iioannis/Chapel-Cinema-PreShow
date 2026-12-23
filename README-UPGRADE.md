# Chapel Cinema — configurable show sequencer

This upgrade replaces the preview-only queue with an ordered list of videos and configurable actions. It uses your existing Windows VLC installation, Start.cmd, config.json, port 8081 and private control link. It does not modify Caddy or CinemaKiosks.

## Install

1. Close the **Cinema - Previews** command window. Leave Caddy and Cinema - Tablets running.
2. Back up your existing `C:\Cinema Utils\Chapel-Cinema-PreShow` folder.
3. Extract this ZIP. Copy the contents of its `Chapel-Cinema-PreShow` folder into your existing folder and replace matching files.
4. Keep your existing `config.json`, `.venv`, and any current Home Assistant dashboard card. This upgrade deliberately does not include a replacement config.json or credentials.
5. Double-click your existing `Start.cmd`. This creates `action-bindings.json` if absent and generates `Home-Assistant-Sequencer.yaml` from your existing webhook ID.
6. In Home Assistant, edit your EXISTING pre-show lighting automation (not the tablet poster/trailer automation). Choose **Edit in YAML**, replace its contents with ALL of `Home-Assistant-Sequencer.yaml`, save, and ensure it is enabled. Its new name is **Cinema - Configurable sequence actions**.
7. Do not add a second automation using the same webhook. The old fixed start/finish/cancel automation must be replaced. Old generated `Home-Assistant-Automation.yaml` on disk is obsolete; do not import it again.
8. Refresh the preview control page. Existing selected videos from the same browser are imported as video-only steps; no hidden lighting is attached. Use **Add pre-show lighting around order** if you want the previous behaviour as editable steps.
9. First test a short sequence: lights both 70%, fade 2 seconds; wait 3 seconds; lights both 10%, fade 2 seconds. Confirm the actual lights respond and check the Home Assistant automation trace if not.

The utility requires Python 3.10+ and python-vlc, as before. No new runtime packages are required. The included test file uses PyYAML for one developer test; users do not need to install it to run the utility.

## Build a show

Available Previews and Available Actions sit side by side. Click **+ Add** and edit the settings directly on the new step. Move steps up/down, duplicate, or remove them. Repeated copies of the same video and action are allowed. Each occurrence has its own configuration.

- **Video:** selected file from your existing preview folder, including its subfolders. VLC waits for actual playback completion; there are no manually entered video durations.
- **Dim / colour lights:** sconces, riser, or both; brightness 0–100%; fade 0–300 seconds; keep existing colour, white temperature, yellow, or custom hue/saturation. Brightness 0 uses light.turn_off with a transition. “Wait for fade” waits for the requested duration after sending; uncheck it to begin the next step while the fade continues. Support for transitions/colour depends on the actual light integration.
- **Wait:** configurable seconds, independent of every other step.
- **Manual cue:** custom instruction; the sequence waits until you press Continue.
- **Projector profile:** enter a profile name and unchanged/2D/3D mode. This is SIMULATION ONLY: no device command is issued. It is recorded in the execution log and the sequence advances. Add a Manual cue if you need to perform and confirm it yourself.
- **Trinnov source:** select a named source; optional settle time after an automated request. Without a mapped script it pauses for manual operation and Continue.
- **Xbox action:** select a named action; optional settle time after an automated request. Without a mapped script it pauses for manual operation and Continue. No Netflix title launch is claimed or implemented.

## Existing lighting behaviour as visible steps

**Add pre-show lighting around order** prepends:
- Both groups at 10%, 3000 K, fade 3 seconds, wait enabled.

It appends:
- Sconces at 0%, fade 10 seconds, wait disabled.
- Riser at 1%, yellow, fade 10 seconds, wait enabled.

The final fades overlap approximately (subject to request delivery latency). All values are editable and all steps can be moved or deleted. Clicking the button again adds another set; it does not hide or merge your steps.

The former `start_fade_seconds` and `finish_fade_seconds` fields in config.json are ignored. There are no automatic start, finish, stop or error lighting cues.

## Save shows

Enter a show name and click Save show. Saved running orders are stored on the PC in `running-orders.json`, shared by browsers using this controller, and persist after restarting. Choose a show and click Load to edit it. Saving with the same name asks before replacement. Clear order clears only the current draft. Your browser also retains its local draft.

A running show uses an immutable copy of the order. Editing/loading is disabled until Stop or completion. You can still use a different browser to view and control the active show; its draft is not the active sequence, so use the status panel and execution log to identify the current step.

## Connect Trinnov and Xbox later

The generated `action-bindings.json` contains your seven existing sconce entity IDs and riser strip entity. It also contains named source/action choices. Empty strings mean manual operation, not pretend success.

For example, after you create and test appropriate Home Assistant scripts, map the choices to their real entity IDs:

```json
"trinnov": {
  "Cinema PC": "script.select_cinema_pc",
  "Xbox": "script.select_cinema_xbox"
},
"xbox": {
  "Power on": "script.xbox_power_on",
  "Open Netflix": "script.xbox_open_netflix",
  "Open Blu-ray player": ""
}
```

These are EXAMPLES; the upgrade does not create these scripts or assume the devices support those commands. Keep empty strings until you have working scripts. You can add further named choices to either mapping. Restart the preview utility and replace the Home Assistant automation again after changes, so its script allowlist stays in sync.

Scripts are launched using script.turn_on. That does not wait for script completion. Set a settle time or add a Manual cue. A future device-feedback adapter can replace fixed waits. Projector profile discovery/control is intentionally not connected yet.

## Playback controls and limitations

- Pause/Resume pauses video playback or freezes the remaining wait time. It cannot pause a physical fade already sent to Hue.
- Continue completes a manual step. Manual Trinnov/Xbox steps expect you to confirm readiness; their automated settle time is not applied.
- Skip stops the current video or ends the current wait/manual/error step and advances. It cannot undo lighting or device actions already sent. Skip is disabled while a network request is in flight; Stop remains available.
- Stop cancels further steps, stops VLC and dismisses the black screen. Lights stay as they are. There is no hidden restore-dim cue.
- Escape on the video window also stops. Closing the command window exits the utility.
- A failed video or failed HTTP request halts the order with an error. Check actual device state, then Skip or Stop. There is no automatic retry or hidden final fade.
- The black fullscreen output remains after a video and after completion until dismissed. Non-video steps before the first video do not force the video window open.
- Home Assistant webhook HTTP success proves request delivery only. It does NOT prove the automation is installed, that an action succeeded, or that a physical device completed its change. Check traces and actual lights during setup.
- An in-flight network request or an already queued HA script cannot be recalled on Stop. Late replies cannot restart the stopped sequence.
- Hue Sync or motion automations may override your lighting; coordinate them with your cinema setup.
- The player is still VLC, not MPC/madVR. Movie libraries, native Blu-ray 3D playback and projector protocol control are not introduced by this upgrade.

## Validation performed

13 automated engine/integration-generation tests passed: video end sequencing, fade timing, nonblocking fades, pause/resume waits, manual/simulated steps, mapped scripts, stale responses after Stop, network failure, playback failure, sequence snapshot, invalid settings and path traversal, and generated YAML parsing. Python compilation and JavaScript syntax checks passed.

Live Windows VLC, your Home Assistant devices, and a rendered browser smoke test have not been verified in this environment. Test a short lighting/video sequence before a screening.


## Hue Sync action (new)

Add **Hue Sync** in Available Actions, then select **Start sync** or **Stop sync** and an optional wait after the request. Starting light sync powers on a configured Hue HDMI Sync Box as well; this targets Light sync, not the separate power switch.

After first launching this update, action-bindings.json gains this section while retaining existing mappings:

```json
"hue_sync": {
  "light_sync_switch": ""
}
```

Set the value to your actual Home Assistant Light sync switch entity ID (not a light entity and not the power switch). Then restart the utility and replace your existing sequencer automation with the regenerated Home-Assistant-Sequencer.yaml. Until configured, the action waits for manual operation and Continue. It does not pretend to start synchronisation.

The Sync Box needs to be set up in Hue and exposed to Home Assistant through a compatible integration, such as https://github.com/mvdwetering/huesyncbox . The action retains the current entertainment area, brightness and HDMI input; mode and intensity can be selected per step as described below. For sconces-only synchronisation, assign the seven sconces to the entertainment area and leave the riser strip out. The box must receive the movie's active HDMI signal.

Use **Stop sync** before ordinary sconce dimming/colour steps, so static lighting is not competing with synchronisation. Stopping sync alone does not set a specific brightness: put a lighting action after it. Stopping the entire sequence still leaves device states unchanged, including active Hue Sync.

Additional validation: Hue Sync manual fallback, start/stop request sequencing, settle time, invalid mode rejection and generated switch service mapping. Total: 16 passing tests. No live Sync Box test performed.


## Hue Sync mode and intensity update

Start sync steps now expose **Sync mode** (Keep existing / Video / Music / Game) and **Intensity** (Keep existing / Subtle / Moderate / High / Intense). Each step stores its own choices. Stop sync does not change either setting. Existing saved shows default to Keep existing, preserving their earlier behaviour.

Keep the three entity mappings you supplied in your live action-bindings.json:

```json
"hue_sync": {
  "light_sync_switch": "switch.philips_hue_sync_box_office_light_sync",
  "light_sync_mode": "select.philips_hue_sync_box_office_sync_mode",
  "light_sync_intensity": "select.philips_hue_sync_box_office_intensity"
}
```

After copying the updated program files, restart Start.cmd and replace the existing sequencer automation with the regenerated Home-Assistant-Sequencer.yaml. Refresh the control page. Select mode and intensity on each Start sync step you wish to configure, and resave any saved shows you edit.

The generated automation applies mode first, then intensity, then ensures light sync is on. Changing the mode can itself start syncing; the order is chosen because intensity applies to the currently selected mode. It resolves the actual capitalization of each Home Assistant select option. Brightness, HDMI input and entertainment area are unchanged. Missing select entity mappings are rejected before starting a sequence if a non-Keep option is requested.

Validation: 18 passing tests, including select order, case matching, field validation and stop behaviour, plus Python and JavaScript syntax checks. Live devices and browser rendering remain untested.
