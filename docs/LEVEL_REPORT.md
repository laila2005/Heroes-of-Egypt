# Heroes of Egypt — level report

How each of the 11 story levels plays: how long it takes, how hard it is, and what makes it fun. These are the results
from the automated play-tests: a test autopilot that plays the way a player does, following the on-screen objective,
walking, driving, flying and answering the panel.

- The **autopilot time** is a straight run by a player who already knows where to go.
- A **first-time player** (the TA) usually needs 1.5–2.5× longer: reading the chats, looking around, taking a wrong turn.
- Stars come from the level's own time targets.

## The levels

| # | Level | What you do | Autopilot result | First-time player | Difficulty | What makes it fun |
|---|---|---|---|---|---|---|
| 1 | Orientation Day (SUTech) | Tutorial: talk to Yara, catch the wind-blown welcome pack, sit, meet your teammate, Dr. Mai puts you in Team 7 | 3★, 106 s (ori361) | 3–4 min | Easy | Learning the controls on a busy campus; the first meeting of Zain and Nour |
| 2 | Decorate the Hara | Hang Ramadan decorations in an Islamic Cairo alley with the kids, using ladders in gusts of wind | 3★, 45 s | 2–3 min | Easy | Co-op ladders, the alley lighting up, the kids cheering |
| 3 | Iftar Rush | Deliver hot meals to families along Al-Azhar Street before Maghrib, around the roadworks | 1–3★, 229–369 s | 6–8 min | Medium | A real race against the Adhan; the route you pick decides the stars |
| 4 | The Pickpocket | Chase a pickpocket through the Al-Hussein crowd; the police make the arrest | 3★, 79–88 s | 2–4 min | Medium | A chase through a packed Ramadan night, ending without violence |
| 5 | The Lantern Workshop | Make a fanous by hand in Taht el-Rab' by Bab Zuweila | 3★, 47 s | 2–3 min | Easy–Medium | Precise crafting and a lantern you made yourself |
| 6 | Ambulance Shift | Three ambulance calls across Cairo in the rain before the shift ends | No teleports: 2 of 3 patients delivered and the 3rd aboard with 0:58 left (autopilot, amb366) | 5–8 min | Medium–Hard | Sirens, rain, traffic giving way, patients helped in time |
| 7 | The Family Iftar | Many small jobs at Zain's home in Downtown before the Adhan | 3★, 124 s | 4–6 min | Medium | The family table filling up; warm, funny family chats |
| 8 | Khamaseen Rescue | Drive the desert road at night in a sandstorm: camels, gusts, a stranded microbus | 3★, 225 s | 6–8 min | Medium–Hard | The storm rolling in, poor visibility, rescuing the passengers |
| 9 | Air Ambulance | Fly the air ambulance to a building site, pick up the patient, land back on the hospital pad | 3★, 106 s | 3–6 min | Hard | Flying over Cairo in the wind and a precise landing on the H |
| 10 | Suhoor on the Nile | Before Fajr on the Corniche: take Rayes Sayed's jet car, load suhoor boxes two at a time and hand them across to four feluccas under sail by matching their speed | 3★, 188 s (nile403) | 5–7 min | Medium | Racing the Fajr Adhan on the river, coming alongside a moving felucca, each boat lighting up with coloured fairy lights when its suhoor arrives, a floating fanous bonus |
| 11 | Eid Eve (finale) | The last night of Ramadan: little Yassin is lost in the crowd. Ask the people at Al-Hussein, follow the Musaharati's drum, drive Abu Yassin's car to the Corniche, find him and bring him home for Eid | 3★, 772 s (eid413) | 10–15 min | Medium | A real detective mission across Cairo with every friend from the story, ending in the reunion, the takbeer and Eid morning |

**Whole story:** about 25 minutes for the autopilot; about **50–75 minutes** for a first-time player.

## Fixed during the final testing

- **Ambulance Shift, "he is stuck, and why is the building floating?"**
  - *Stuck:* the patient was invisible (the patient models were saved switched off), and there was no driving route between
    two districts, so the van had nowhere to go. Both are fixed: the patient shows and the route exists.
  - *Floating building:* a rule that removed shop signs also removed the ground floor of some buildings, so the floors
    above hung in the air. The rule now keeps the ground floors.
- **Iftar Rush:** the construction barriers no longer trap the car.
- **Khamaseen Rescue:** the long empty drive now has events along the way (camels, gusts, a stop to help). The van
  takes U-turns at the real gaps in the central reservation instead of driving backwards.
- **Overlapping text:** Windows fonts that failed to load in the editor made lines draw over each other (for example the
  name and job of the person you talk to). Broken fonts are now detected and a working font is used instead.
- **Frame rate:** small far-away details are no longer drawn, so the frame rate roughly doubled when looking over the city
  (Air Ambulance: 18 → 34 fps; Khamaseen: 22–35 → 79–91 fps).
- **Graduation:**
  - Zain wears a suit and tie for the presentation. Nour wears a navy coat, white top, long black skirt and polished
    shoes, and keeps her hijab.
  - In single player Nour stands beside Zain at the presentation in person. She is no longer "on the phone" at her own
    graduation.
  - Talking at the table always reaches the examiner, even across it, not a passer-by standing next to you.
  - Eng. Rania wears a navy trouser suit. Before, she had blue hair and a sleeveless dress.
  - The ready-made chat replies are no longer Ramadan greetings in June.
  - You now start a few steps from the bus shelter, facing the presentation. Before, you started against the shelter's
    back panel, with the camera in a wall.

## Update, 6 December 2026

### Level 1 Orientation reworked
The user said Orientation was boring and unclear. The old separate "Run" and "Jump" steps waited up to 35 s each, and the
Jump step had no gold marker. New flow:

- Walk to Yara (she calls you over).
- Talk to her (E).
- The wind scatters your welcome pack: grab 3 glowing pieces (student ID, campus map, SUTech cap) on the plaza. They are
  placed along the walks the level uses next.
- Run and jump hints now come as toasts, with "Nice jump!" and running feedback.
- Sit at the cafeteria.
- Say hi to the student by the palms.
- Dr. Mai Salem announces Team 7.
- Street-deed pop-ups are suppressed during Orientation, so there is only one gold marker.
- Orientation start (earlier test ori343): Zain starts at the SUTech campus. When the goal is more than 8 km away, the gold
  marker redirects to the SUTech bus stop, and the campus bus refuses to leave during Orientation. Result: 3 stars in 125 s.
- Final test with the hint and auto-finish (ori361): welcome pack 5-9 m from the desk, 3 stars in 106 s, then Decorate the Hara 3 stars in 47 s.

### Every level: "NEXT" / "YOUR GOAL" banner
- A big centre-screen "NEXT" / "YOUR GOAL" banner announces each new story step for about 4 s.
- It waits while the level title card, a conversation or a choice is open.

### Ambulance Shift moved to a new hospital
- New Downtown Emergency Hospital on Mohamed Sabry Abou Alam Street, 152 m from Talaat Harb Square.
- 16 call spots on wide Downtown streets; calls come within 600 m.
- The shift starts at the hospital ambulance bay.
- Traffic now pulls over and slows for an ambulance with its lights on.
- The siren sound can be muted (N key / D-pad down while driving, or Settings > Ambulance siren). The lights keep flashing.
- Correction: an older 139 s Ambulance pass used a test teleport, so it does not count. The 139 s in the table above is
  not a valid result for the new level.

### Test-harness fix
- When the Unity window was minimised, the Input System dropped the test's simulated keyboard, so Zain stood still in two
  runs (amb342, ori346). Those were not game bugs.
- The capture bridge now makes input ignore window focus during tests and restores the defaults afterwards.
- Ambulance Shift full re-test on Downtown streets, with no teleports (amb366, 800 s):
  - Call 1 delivered at about 3:20 and call 2 at about 8:50.
  - At the end of the test the third patient was aboard, 290 m from the hospital, with 0:58 of the shift left.
  - No errors and no failure. The autopilot got stuck 36 times on Downtown corners, so a person driving should finish
    comfortably.
- Fix from that run: when the ambulance backed against a building, the chase camera went inside the wall. Its wall check
  only saw the first collider, often the car's own roof. It now stops at the nearest wall that is not the car or the hero.

### Car radio
- In any car, van, boat or helicopter, press **R** (Shift+R goes back; the gamepad D-pad left/right also works) to
  change station. A small card above the speedometer shows the station and the song title in English and Arabic.
- Stations: Mahragan FM 98.6, Masr Pop 101.3, Tarab Classics 89.1, Leil Lo-Fi 94.7 and My Music, plus Off.
  The first four play original Arabic-style tracks made for the game (Tools/make_radio.py), two per station. Tuning in
  lands in the middle of a song, as on a real radio.
- **My Music:** put your own mp3, ogg or wav files in the `Radio` folder next to HeroesOfEgypt.exe and they play on that
  station. The game music fades out while the radio plays, and the radio dips under dialogue.

### Decorate the Hara: the evening payoff
- The kids talked about "five spots" while the alley has two (the foil garland, then the big fanous on a string of
  lights). Farida, Mido and their chat knowledge now describe exactly those two.
- At "That evening..." the player's camera used to look down at Zain, so the lit decorations were off-screen. The heroes
  now stand by the first ladder facing down the alley, and the camera tilts up at the garland and the big fanous.
- The string lights are brighter (2.4x, with a wider reach), so the alley glows at night.
- After the crescent is announced, the clock showed "Ramadan day 15". It now shows "Ramadan day 1" on the eve of
  Ramadan.
- Re-tested with the level passed early (haranight386/387): the whole ending plays, with the decorations already up and
  the fanous and lights in view.

## Update, 6 December 2026 (evening): play-test feedback

The user played the whole game and asked for four changes. All four are done.

### Khamaseen Rescue: the van drives the right way round
- The rescue van drove rear-first. The automatic check that finds a model's front (from the roof shape) picked the back
  of the van.
- The van's front is now set by hand after checking it by eye, so it drives front-first.

### Air Ambulance: you can cancel a landing
- Pressing E in the air starts an automatic landing. Close to a building it could get stuck pushing against a roof edge.
- Now **press E again or climb (Space)** to cancel the landing and fly yourself. A toast says so when the landing starts.
- If the landing makes no progress for about 1.6 s (a ledge, a wall, a mast underneath), it stops by itself and says
  "Can't land here - something is in the way. Fly to open ground and press E again".

### New level 10: Suhoor on the Nile
- Before Fajr on the 25th of Ramadan, the suhoor kitchen boat's engine has died at the Nile Jet Cars pontoon by the
  Qasr el-Nil Bridge. Rayes Sayed, a felucca captain, asks the heroes to take his red jet car.
- Load two suhoor boxes at a time and hand them across to four feluccas full of families. They keep sailing, so you come
  alongside and match their speed for a moment. Going too fast gets "too fast - match her speed".
- Each felucca lights its lantern and strings of coloured fairy lights when her suhoor arrives, so the river visibly
  lights up as you deliver. A floating fanous drifts on the water for a bonus.
- Beat the Fajr Adhan (9 minutes). The closing scene has the feluccas anchored and lit by the dock while the Adhan plays.
- The river now has more feluccas in general: 6 under sail on two lanes and 3 moored with string lights.

### New level 11 (finale): Eid Eve, replacing Graduation
- The user found the Graduation level not enjoyable and asked for a real mission with a better story. Graduation is no
  longer in the level list (its code is kept).
- Eid Eve, the last night of Ramadan: Mido runs up in a panic. His little cousin Yassin went to Al-Hussein for an Eid
  balloon and got lost in the crowd. Umm Yassin gives the heroes the keys to Abu Yassin's car.
- **Investigate:** go to Al-Hussein and ask three witnesses in any order: Amm Reda, Amm Saad the balloon seller and
  Captain Tarek. Each gives a clue.
- **Follow the drum:** find the Musaharati, Amm Bayoumi, walking his last round. He saw Yassin get into a family's
  microbus to the Corniche.
- **Drive:** take Abu Yassin's car from Al-Azhar Street across Cairo to the Corniche, then find Yassin on the jet-car
  pontoon with Tant Hoda, the mother who looked after him.
- **Home for Eid:** drive him back to the hara. Yassin runs to his mother, the takbeer starts, and the story ends on
  Eid morning with every friend from the story: "Same team next year?" - "Team 7. Always."
- Result: the autopilot plays the whole finale with no teleports: Mido, the three witnesses, the Musaharati, the 3 km
  drive to the Corniche, the walk down the ramp and gangway to Yassin and Tant Hoda on the pontoon, the drive home and
  the Eid-morning outro. 3★ in 772 s (eid413), then the credits roll.

### Traffic on the flyovers no longer flies
- The user saw cars floating above the bridges. Each car's height came from the highest thing above its lane, so under
  an overhead sign gantry, a lamp or a flyover crossing above, the car climbed into the air. On the ramps the cars also
  stayed level instead of tilting.
- Now a flyover lane only takes heights from the deck itself, picking the smoothest path along the deck. Cars follow
  the deck's height between lane points and tilt nose-up and nose-down on the ramps. Lanes that leave the deck in mid-air
  are no longer used.

### Eid Eve: the drive to the Nile now has a route
- The walking and driving map (what the gold route trail follows) stopped about 450 m short of the Nile, so on the 3 km
  night drive from Al-Azhar Street to the Nile Jet Cars dock the trail had nothing to show and only a distant marker
  pointed the way. The map is now baked once more after the dock is built, out to the river bank (3383 x 965 m).
- The ramp and gangway down to the pontoon were walkable, but the map did not join across them, so the trail stopped
  on the Corniche 12 m short of Yassin. A link now joins the foot of the ramp to the pontoon's deck.
- The test autopilot now also gets out of the car when the car's route already ends where it is parked and the goal is
  close on foot (before, it waited in the car on the Corniche, 44 m from Yassin). Players were never affected: the goal
  says "Park and walk down to the pontoon".
- The river rescue (a hero who ends up down in the Nile is put back on the Corniche) now also catches a hero standing
  in the water right against the embankment, with the railing between them and the bank. Before, that corner could
  keep a hero stuck.

### Checked on the rebuilt world
- Flyovers (overhead shots of the Al-Azhar and 6th October flyovers at five moments): buses and taxis sit on the deck
  with their shadows under them.
- Suhoor on the Nile: the chase camera used to float high over the jet car and lose it, because the boat's spray (a
  particle effect) was counted as part of the car's size. Only the body counts now (red jet car: 4.7 x 1.7 m). The
  camera sits 7.7 m behind and 3.5 m up, with the jet car clearly in view while driving.

### Modest clothes everywhere
- Three characters wore clothes that don't fit Egyptian streets, and they are now dressed modestly:
  - **Hannah, the German tourist at Al-Hussein (Pickpocket):** she wore short hiking shorts. She now wears a light-blue
    T-shirt and long khaki trousers.
  - **Mama at the Family Iftar:** she wore a sleeveless knee-length dress. She now wears a deep-blue house abaya and a
    light beige hijab, like the other mothers in the story.
  - **The street and campus crowds:** the sleeveless knee-length dress is no longer used for anyone walking around.
- On the ambient feluccas on the Nile, the two women in shorts are now a woman in an abaya and a woman in a trouser suit,
  and the two men in a vest and shorts are now a man in a suit and a man in work clothes.
- The women in the crowds wear an abaya and hijab (five colours) or a trouser suit. A girl in shorts only appears as a
  small child; the man in a vest and shorts only sits in a few jet cars and in one family's felucca at night.

### Smaller fixes from this round
- From Family Iftar to Khamaseen Rescue: when Family Iftar ended, the flat was hidden before Zain was moved to the next
  level, so he fell 12.8 m from the 3rd floor to the street and started Khamaseen Rescue on 26 health. Now both heroes
  are held still from the fade-out until they stand at the next start, and every level starts on full health.
- Family Iftar, test autopilot: the flat has no walking map, so the autopilot couldn't do the jobs indoors (Tant Mona's
  plate, the dates tray). Recording runs use a test step that does the current job; with it the level finished with
  3★ in 118 s.
- Eid Eve: Mido really runs up the alley to the heroes at the start, and the camera turns to him.
- The hara kids' chat knowledge (Mido, Farida) was stale in the saved character files ("five spots") and is regenerated
  from the current story: a garland, then the big fanous on a string of lights.
- Offline chat replies now end their sentences properly.
- Dialogue server, local-model mode: after every reply it crashed while writing its log line (it expected Claude's
  token-count names). The reply still reached the game, but the log was lost. It now logs the local model's own
  counts and its name.

## Before the demo

- **Restart Unity once before the discussion.** In a long editor session Windows can stop loading the UI fonts. The game
  then uses Unity's built-in font, which is readable but plainer. After a restart the nicer fonts are back.
- **NPC chats:** start the dialogue server first (`Server\run_mock.ps1` needs nothing; see `Server/README.md`). Without
  it, NPCs answer with their written lines, so the game still works.
- **Controls:** keyboard and mouse play Zain; press A on a gamepad to join as Nour.
