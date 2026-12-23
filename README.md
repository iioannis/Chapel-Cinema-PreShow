# Chapel Cinema — Preview controller

This is a first local Windows version, configured for:
- Previews: K:\Trailers\Previews (including subfolders)
- Cinema PC: 192.168.1.172, control page on port 8081
- Home Assistant: http://192.168.1.155:8123
- Seven sconces: hue_color_lamp_6, _7, _9, _8, _11, _10, _12
- Riser: light.hue_lightstrip_1

The controller embeds the installed VLC playback engine in a fullscreen black window. It plays original local files; it does not use browser video playback or Caddy for the projector. Your Caddy/tablet poster setup continues independently on port 8080.

## 1. Install on the cinema PC

Extract this entire ZIP into C:\CinemaPreShow (not inside the Caddy-served folder).
Install 64-bit Python 3.11 or newer from https://www.python.org/downloads/windows/ with tkinter and the Python launcher. Use 64-bit VLC 3.x from https://www.videolan.org/vlc/ installed in C:\Program Files\VideoLAN\VLC. If VLC is elsewhere, edit vlc_directory in config.json, preserving JSON double backslashes.
Double-click Install.cmd once. It creates an isolated Python environment and installs python-vlc.
Run as your normal signed-in Windows user, not Administrator, so mapped K: remains available. No video files are changed.

## 2. Add the lighting automation

In Home Assistant: Settings > Automations & scenes > Create automation > Create new automation > menu > Edit in YAML.
Replace the editor content with Home-Assistant-Automation.yaml. Save and enable it. The webhook ID is already matched to config.json; no Home Assistant access token is required. Keep both files private.

Pre-show and Cancel: sconces 10%, riser 10%, over 3 seconds.
Successful final preview completion: sconces fade off and riser fades to 2%, over 10 seconds.
Colours remain unchanged. To change brightness or transition lengths, edit the automation; if changing transition lengths also adjust the matching wait seconds in config.json.

A webhook HTTP success means only that the request was received: it does not prove that the automation exists/enabled or that the bulbs responded. Test both lighting buttons and check the actual lights before the first screening. View the automation trace if nothing happens.

Disable Hue Sync and any conflicting motion or scheduled lighting during the screening. This version does not change these because their entities were not supplied. Independent automations can otherwise override the fades.

## 3. Start the controller

Before launching, use Windows display settings to make the projector the MAIN display (or use projector-only output). The fullscreen video window uses the main display. Set the Windows default sound output to the HDMI device feeding Trinnov. Turn on Do Not Disturb and prevent PC sleep for the screening.
Close other VLC playback. Double-click Start.cmd and keep its console open. If Windows Firewall prompts, allow Python on your private home network only. Port 8081 must be reachable from your phone/tablets; no router port forwarding is needed.
A control page opens automatically. A private link is also printed and saved as Control-Link.txt. Use that complete link on your phone/tablet. The token fragment grants control, so do not share the link publicly.
Create a Windows desktop shortcut to Start.cmd if desired.

If K: is disconnected or the preview list is empty, reconnect the drive and use Refresh folder. The controller reads .mp4, .mkv, .mov, .m4v, .avi, .webm and .ts. A recognised extension is not a guarantee that VLC supports the file's codec.

## 4. Add the control page to Home Assistant

Home-Assistant-Dashboard-Card.yaml contains a ready-to-paste button card opening the private control page. Dashboard > Edit > Add card > Manual, paste it and save. This opens a separate control page to avoid mixed-content iframe issues. The page can also be bookmarked directly.

Select previews with Add. Reorder with up/down buttons. Start previews runs the queue once. Selections are remembered in that browser only; all controllers see the live playback status, but selection lists are not synchronized across browsers.

The fullscreen black window appears first, then the pre-show lighting cue is sent. After the 3-second fade wait, the first video starts. Each real VLC Ended state advances to the next file. Only the last natural ending triggers the final lighting cue. No video durations are entered.

After the final fade wait, the control page says to switch to Xbox/Blu-ray. The projector stays black until you change input or press Dismiss black screen. The controller never starts your Xbox or changes the Trinnov input.

Pause/Resume leaves lighting unchanged. Cancel stops playback, closes the video window and requests pre-show dim lighting. Escape on the PC also cancels. Cancel is intentionally different from natural completion. A VLC playback error requests pre-show lighting and does not trigger the final fade. A Home Assistant network failure stops progression and displays an error; resolve it and Cancel/restart.

## 5. First test

1. Test pre-show lights and final fade; confirm all seven sconces and the strip respond.
2. Start two short previews. Check the correct projector display, HDMI sound, order and fullscreen scaling.
3. Pause midway: lights should not change. Cancel: the final fade must not run.
4. Start again and let both videos finish. Confirm the sconces fade off and the strip fades to 2%.
5. Check that the black screen remains while you switch inputs.

## Picture/audio considerations

This player uses VLC's own rendering and the default Windows audio device, not madVR. It does not inherit all settings from the VLC desktop app. HDR, bitstreaming, channel mapping, refresh rate and 4K decoding performance need checking on your actual PC/projector/Trinnov chain. There may be a short black gap or HDMI resync between files; seamless playback is not promised. Windows audio should be configured for the intended channel layout. Dedicated passthrough settings can be added after testing.

## Validation and scope

Automated tests with a simulated VLC/Tk environment passed: confined file paths, rejected missing/unsupported paths, authentication, folder enumeration, ordered playback, pause/resume, final-completion-only fading, cancellation and playback-error suppression. Python syntax and Home Assistant YAML parsing were checked. Windows libVLC rendering, physical Hue transitions and your network have NOT been tested from here.

This is a local first version, not an installed or remotely verified system. Preview selection is a browser front end; Python provides the folder scan and playback control that a static Caddy page cannot perform alone. No poster thumbnails, automatic input switching, feature playback or shutdown are implemented yet.
