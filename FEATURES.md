# Chapel Cinema PreShow 2.4.3

## Trailer playlists

Adjacent preview steps launch together in a temporary MPC-BE playlist, including repeated files. A non-video step ends the group. The next cue waits for the dedicated process to exit. Disable shuffle, repeat and automatic folder additions in MPC-BE. Keep the playlist panel hidden. For a black idle screen use a blank internal logo or choose Cinema-Black.bmp in the project folder as the external logo in MPC-BE. This is a one-time player preference.

Pause and Stop apply to the player. Next trailer requests MPC-BE Next File. End playlist closes the group and continues with the next cue. Recognition of individual clips depends on window titles. When titles are unavailable the group is shown without a per-clip duration. Closing the player manually can advance the show. Use Stop in PreShow to cancel. A decoder change can still produce a short black interval. To revert to individual launches set "preview_playlists" to false in feature-settings.json and restart.

## Posters and editions

Start Studio, then PreShow under the same Windows account. PreShow reads the existing TMDB_READ_TOKEN from the environment or the Windows user setting. The configured indicator means a value was found. It does not validate the token. No credential goes into the page or project. The first library load queries TMDB for movie IDs or titles and years and downloads artwork. Local JPEG files and published Studio art take precedence unless you explicitly choose a replacement.

The wall displays grouped editions. Open a movie, use up/down to change edition, then Play now. Sequencer results remain per edition. Adults can open Change poster or correct match, search for the film and choose an image. Refresh films after background matching to regroup newly identified duplicates. Ambiguous results require selection. UK certificates from TMDB are informational only.

PreShow reads the Studio 1.9.3 catalogue database in read-only mode for matching entries, with title search as a fallback. Only Studio controls publication and permissions. Manual matches and overrides are local to PreShow under %LOCALAPPDATA%\ChapelCinema\Artwork. After a same-folder rename rescan Studio before refreshing PreShow. Artwork can follow an unchanged source using folder, size and modification time. Saved show identifiers are not rewritten.


Choose Altitude in MPC-BE playback screen. The default persists across restarts. Add a screen cue before a clip to change outputs for the rest of that show or until another cue. Test a short preview first. MPC-BE opens once per uninterrupted run of previews. PreShow checks the window position after launch and attempts to correct it. An initial flash on another screen is possible.

Browse poster wall opens the film library. Use arrows or the D-pad/left stick, Enter or A for details and again for playback, Escape or B to go back and / or Y for filters. Use the local 127.0.0.1 control page with browser focus for gamepads. Direct playback bypasses the running order and its automation. Confirm 3D settings before starting. Studio supplies published artwork. For scanned titles add poster.jpg, folder.jpg or a matching film JPEG beside the film or use the poster_directory setting with title.jpg. Missing art uses a title card.


Upgrade your existing sequencer. Keep config.json, action-bindings.json, running-orders.json and .venv in place. Close the old controller before updating. Start.cmd launches this copy. Refresh your tablet after restarting. Existing shows can run without Studio.

1. On first install only, copy feature-settings.example.json to feature-settings.json. Check the MPC executable, library root and Windows display name. Use extended displays. Select the cinema screen in PreShow. Set madVR to output SDR for Titan 3D and disable smooth motion. Reset pan and scan. Use normal size and no scaling for raster. PreShow checks the signal but cannot verify projector mode or madVR settings.
2. Run Mastering Studio 1.8.0 or later locally. Set a parent PIN in Family & library. On the cinema PC choose Adults and enter the PIN on the loopback page. From a tablet run Unlock-Features.cmd on the PC first, then choose Adults. Studio authorises the session for about one hour. All trusted private control links share this access. Kids filters to published editions Studio permits for Genevieve. Use Lock adults to end the PreShow session. Keep controller links private. Running orders, logs and browser drafts can reveal film names even when the catalogue is locked. The former viewer setting no longer selects the operator profile.
3. Refresh films after a scan. Adults includes published editions, originals and complete verified masters. Samples, eye intermediates and unverified outputs are excluded. The studio_directory default is C:\Video Editing Utils\CinemaMasteringPipeline. Adjust it for other installations. The library_root parent must be Studio's movie root. Unpublished items use installed Studio code and local tools for inspection. No library copy is created. Some MVC, sequential or ambiguous layouts are browse-only until a compatible edition is available. Published playback still requires matching playback JSON.

Select a card, check setup, and add or replace the feature after previews. Select Hue and Trinnov cues separately. The filters combine across categories. Audio format and channel layout must match the same track. Atmos and DTS:X may come from title hints, indicated by (title). All HDR includes Dolby Vision, HDR10, HLG and PQ. HDR10 is inferred from 10-bit PQ and BT.2020 metadata, not certification or proof of mastering. Stacked raster and full stereo use per-eye resolution. The raw dimensions appear alongside the label.

4. Start checks the feature before any actions. By default set the exact timing yourself. With switch_display true the app attempts an existing Windows mode at handoff and checks the active signal. No custom modes are created. Confirm the Titan mode and glasses within 45 seconds. Continue starts a new MPC process. Use MPC for pause. Stop terminates that process. The app attempts to restore its display changes on exit, stop, error or timeout. If interrupted externally check Windows manually.
5. MPC closing, including early closure, requires manual confirmation before subsequent cues. Disable 3D before continuing. The legacy projector step remains simulated. Rehearse with a short clip and the operator present.

## Checking cinema cues in 2.3.1

Open Home Assistant connections and choose Check cue mappings. Edit action-bindings.json in this folder if needed and restart PreShow. Use the Hue light sync switch, the mode and intensity selects, real light entity IDs and a tested Home Assistant script for the Trinnov source. A source label alone cannot change an input. Give the HDMI signal time to settle before starting sync. Stop sync before dimming the same lamps.

Start.cmd uses the existing webhook. Copy the generated Home-Assistant-Sequencer.yaml into the existing Home Assistant automation after any binding changes and enable it. Keep the webhook ID private. Check the automation trace after a test cue. A webhook response alone cannot confirm execution.

Alternatively close the original server and run Start-Direct-HA.cmd. Verify the printed URL before entering a Home Assistant long-lived token for this session. Use a trusted connection, preferably HTTPS. No token is written to the project. This mode bypasses the automation for all device cues and requires the same action-bindings.json. The check lists missing entities and states. Switch state is checked after sync commands. Light and script requests confirm service acceptance only. A script can start without the hardware completing the input change. No automatic retries.

## Native MPC-BE playback

Files with no recognised projector profile, including block_lr and block_rl, automatically open in MPC-BE on the selected screen using the current Windows mode. This works from the poster wall and in saved shows. No per-movie setup is needed. Earlier device cues still run after startup checks pass. To wait for the operator before launch, select Pause for confirmation before playback. Previously saved manualDisplay checks retain this pause. Recognised custom raster profiles still require the appropriate display signal and confirmation. Access checks, file validation, and the post-film prompt for remaining cues are unchanged.

The optional Remember MPC-BE Side by Side button under Check setup records a reminder for identified block stereo files. It does not change decoder settings or control the projector. Select Side by Side on the Titan only when MPC-BE displays two views side by side.
