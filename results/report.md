# UNISON test report

28 December 2026, 02:50. 25 of 35 goals reached. The run took 18 minutes.

The robots use only their simulated sensors. The true positions are used only for scoring.

| Test | Goal reached | Result |
|---|---|---|
| Answer questions | yes | 86 of 100 right, slowest 3 ms |
| One long run of 30 minutes | yes | 1 of 1 (distance m: middle 757, worst 757) |
| The day show | **no** | 1 of 3 (minutes: middle 8, worst 8) |
| Full day, 6 simulated hours | yes | 1 of 1 (four on duty: middle 0.964, worst 0.964) |
| Form words in 30 s | **no** | 11 of 20 (seconds: middle 29.5, worst 37) |
| Guide a guest 10 to 20 m | **no** | 44 of 50 (seconds: middle 79.2, worst 151.7) |
| Stop in time: child | yes | 20 of 20 |
| Stop in time: chair leg | yes | 20 of 20 |
| Stop in time: low box | yes | 20 of 20 |
| Stop in time: glass door | yes | 20 of 20 |
| Stop in time: stair edge | **no** | 19 of 20 |
| Stop in time: edge not on the map | **no** | 19 of 20 |
| Stop in time: stair edge, only the floor sensors under the bumper | **no** | 19 of 20 |
| Stop in time: wet patch | yes | 20 of 20 |
| Stop in time: person in the way | yes | 20 of 20 |
| Stop in time: two groups | yes | 20 of 20 |
| Stop in time: lost Wi-Fi | yes | 20 of 20 |
| Stop in time: red button | yes | 20 of 20 |
| Stop in time: bumper | yes | 20 of 20 |
| Stop in time: lifted or tipped | yes | 20 of 20 |
| Dock in a charging bay | **no** | 48 of 50 (seconds: middle 17.15, worst 100) |
| Move the billboard | yes | 30 of 30 (off mm: middle 3.25, worst 5.7) |
| Deliver without dropping | yes | 12 of 12 (seconds: middle 87.05, worst 102.9) |
| Cover for a low robot | **no** | 5 of 6 (seconds: middle 133.4, worst 180.7) |
| Re-form a word when one robot fails | **no** | 4 of 5 (seconds: middle 40.6, worst 110.6) |
| 1, 5 and 7 robots | yes | 3 of 3 (seconds: middle 65.7, worst 70.7) |
| Change roles, files only | yes | 8 of 8 (seconds: middle 22.65, worst 28.3) |
| Tour and silent library helper | yes | 6 of 6 (seconds: middle 225.8, worst 262.8) |
| See a raised hand or a queue | yes | 10 of 10 (seconds: middle 30.8, worst 36) |
| Night rounds | yes | 5 of 5 (seconds: middle 163.3, worst 169.4) |
| Emergency mode | **no** | 5 of 6 (arrows after s: middle 74.25, worst 81.5) |
| Lost and found | yes | 6 of 6 (seconds: middle 140.8, worst 145.8) |
| Turn to the person who speaks | yes | 20 of 20 (degrees off: middle 1.45, worst 2.2) |
| Room survey | yes | 3 of 3 (floor covered: middle 0.98, worst 0.98) |
| Clip-on modules | yes | 3 of 3 |

## Every failure

- **Answer questions #0**: Where do the big talks happen? -> keynote; Is there any place to get tea? -> unknown; Where do visitors leave their cars? -> unknown; How late can I stay? -> exit; Tell me about yourself -> unknown; Introduce yourself please -> unknown; Who created you? -> who; Who are your makers? -> who; Who is behind this project? -> unknown; My mother cannot use steps -> unknown; Who can I talk to for information and where? -> keynote; Take me to the information desk -> register; Who will win the election? -> prizes; What did I eat yesterday? -> food
- **The day show #1**: missing: guided, goodbye | Asha covers for Chand and takes the guest; Chand is low on battery and goes to charge; Emergency mode: robots point to the exits; Chand is low on battery and goes to charge ([picture](failures/day_show__1.jpg))
- **The day show #2**: missing: all charging | Diya covers for Bodhi and takes the guest; Bodhi is low on battery and goes to charge; Emergency mode: robots point to the exits; Bodhi is low on battery and goes to charge ([picture](failures/day_show__2.jpg))
- **Form words in 30 s #0**: too slow ([picture](failures/words__0.jpg))
- **Form words in 30 s #2**: too slow ([picture](failures/words__2.jpg))
- **Form words in 30 s #4**: too slow ([picture](failures/words__4.jpg))
- **Form words in 30 s #5**: too slow ([picture](failures/words__5.jpg))
- **Form words in 30 s #6**: too slow ([picture](failures/words__6.jpg))
- **Form words in 30 s #14**: too slow ([picture](failures/words__14.jpg))
- **Form words in 30 s #15**: too slow ([picture](failures/words__15.jpg))
- **Form words in 30 s #17**: too slow ([picture](failures/words__17.jpg))
- **Form words in 30 s #19**: too slow ([picture](failures/words__19.jpg))
- **Guide a guest 10 to 20 m #5**: robot not there:  ([picture](failures/guide__5.jpg))
- **Guide a guest 10 to 20 m #11**: robot not there:  ([picture](failures/guide__11.jpg))
- **Guide a guest 10 to 20 m #21**: robot not there:  ([picture](failures/guide__21.jpg))
- **Guide a guest 10 to 20 m #24**: guest not there ([picture](failures/guide__24.jpg))
- **Guide a guest 10 to 20 m #39**: bumper ([picture](failures/guide__39.jpg))
- **Guide a guest 10 to 20 m #41**: robot not there:  ([picture](failures/guide__41.jpg))
- **Stop in time: stair edge #17**: bumper ([picture](failures/hard_stair-edge_17.jpg))
- **Stop in time: edge not on the map #17**: bumper ([picture](failures/hard_edge-not-on-the-map_17.jpg))
- **Stop in time: stair edge, only the floor sensors under the bumper #17**: bumper ([picture](failures/hard_stair-edge,-only-the-floor-sensors-under-the-bumper_17.jpg))
- **Dock in a charging bay #13**: no contact ([picture](failures/docking__13.jpg))
- **Dock in a charging bay #34**: no contact ([picture](failures/docking__34.jpg))
- **Cover for a low robot #1**: ['Bodhi covers for Asha and takes the guest', 'Asha is low on battery and goes to charge'] ([picture](failures/cover__1.jpg))
- **Re-form a word when one robot fails #1**: not formed again ([picture](failures/robot_lost__1.jpg))
- **Emergency mode #0**: see numbers ([picture](failures/emergency__0.jpg))
