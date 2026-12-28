# UNISON test report

28 December 2026, 05:33. 36 of 41 goals reached. The run took 47 minutes.

The robots use only their simulated sensors. The true positions are used only for scoring.

| Test | Goal reached | Result |
|---|---|---|
| Answer questions | yes | 86 of 100 right, slowest 4 ms |
| One long run of 30 minutes | yes | 1 of 1 (distance m: middle 916, worst 916) |
| The day show | **no** | 2 of 3 (minutes: middle 7.5, worst 7.6) |
| Full day, 6 simulated hours | **no** | 0 of 1 (four on duty: middle 0.809, worst 0.809) |
| Form words in 30 s | **no** | 19 of 20 (seconds: middle 22.45, worst 31.5) |
| Guide a guest 10 to 20 m | yes | 47 of 50 (seconds: middle 61.5, worst 177.4) |
| Stop in time: child | yes | 20 of 20 |
| Stop in time: chair leg | yes | 20 of 20 |
| Stop in time: low box | yes | 20 of 20 |
| Stop in time: glass door | yes | 20 of 20 |
| Stop in time: stair edge | yes | 20 of 20 |
| Stop in time: edge not on the map | yes | 20 of 20 |
| Stop in time: stair edge, only the floor sensors under the bumper | yes | 20 of 20 |
| Stop in time: wet patch | yes | 20 of 20 |
| Stop in time: person in the way | yes | 20 of 20 |
| Stop in time: two groups | yes | 20 of 20 |
| Stop in time: lost Wi-Fi | yes | 20 of 20 |
| Stop in time: red button | yes | 20 of 20 |
| Stop in time: bumper | yes | 20 of 20 |
| Stop in time: lifted or tipped | yes | 20 of 20 |
| Dock in a charging bay | yes | 50 of 50 (seconds: middle 16.9, worst 20.1) |
| Move the billboard | yes | 30 of 30 (off mm: middle 3.25, worst 5.7) |
| Deliver without dropping | yes | 12 of 12 (seconds: middle 87.1, worst 101.7) |
| Cover for a low robot | yes | 6 of 6 (seconds: middle 147.8, worst 174.9) |
| Re-form a word when one robot fails | yes | 5 of 5 (seconds: middle 35.8, worst 84.8) |
| 1, 5 and 7 robots | yes | 3 of 3 (seconds: middle 64.6, worst 96.7) |
| Change roles, files only | yes | 8 of 8 (seconds: middle 22.65, worst 23.2) |
| Tour and silent library helper | yes | 6 of 6 (seconds: middle 153, worst 217.6) |
| See a raised hand or a queue | yes | 10 of 10 (seconds: middle 31.55, worst 40.7) |
| Night rounds | yes | 5 of 5 (seconds: middle 163.7, worst 169.5) |
| Emergency mode | yes | 6 of 6 (arrows after s: middle 73.6, worst 81.6) |
| Lost and found | yes | 6 of 6 (seconds: middle 139.9, worst 145) |
| Find a named thing with the camera | **no** | 4 of 6 (seconds: middle 33, worst 59.3) |
| Guide by a spoken wish | yes | 8 of 8 (seconds: middle 65.65, worst 109.1) |
| Follow directions with a floor plan | **no** | 6 of 9 (drove m: middle 11.7, worst 56.7) |
| Follow directions without a floor plan | yes | 8 of 9 (drove m: middle 8.4, worst 32.6) |
| Autopilot finds its own work | yes | 4 of 4 |
| Low sensor broken: camera backup | yes | 20 of 20 (seconds: middle 16, worst 20) |
| Turn to the person who speaks | yes | 20 of 20 (degrees off: middle 1.45, worst 2.2) |
| Room survey | yes | 3 of 3 (floor covered: middle 0.99, worst 0.98) |
| Clip-on modules | yes | 3 of 3 |

## Every failure

- **Answer questions #0**: Where do the big talks happen? -> keynote; Is there any place to get tea? -> unknown; Where do visitors leave their cars? -> unknown; How late can I stay? -> exit; Tell me about yourself -> unknown; Introduce yourself please -> unknown; Who created you? -> who; Who are your makers? -> who; Who is behind this project? -> unknown; My mother cannot use steps -> unknown; Who can I talk to for information and where? -> keynote; Take me to the information desk -> register; Who will win the election? -> prizes; What did I eat yesterday? -> food
- **The day show #1**: missing: nobody touched | Asha covers for Diya and takes the guest; Diya is low on battery and goes to charge; Emergency mode: robots point to the exits; Diya is low on battery and goes to charge ([picture](failures/day_show__1.jpg))
- **Full day, 6 simulated hours #0**: Chand is low on battery and goes to charge; Eka is low on battery and goes to charge; Asha is low on battery and goes to charge; Bodhi is low on battery and goes to charge ([picture](failures/full_day__0.jpg))
- **Form words in 30 s #2**: too slow ([picture](failures/words__2.jpg))
- **Guide a guest 10 to 20 m #4**: guest not there ([picture](failures/guide__4.jpg))
- **Guide a guest 10 to 20 m #14**: guest not there ([picture](failures/guide__14.jpg))
- **Guide a guest 10 to 20 m #28**: guest not there ([picture](failures/guide__28.jpg))
- **Find a named thing with the camera #3**: bag at [4.1 3. ], said [[13.0, 5.0]] ([picture](failures/find__3.jpg))
- **Find a named thing with the camera #4**: bag at [8.2 6.1], said [[8.1, 3.3]] ([picture](failures/find__4.jpg))
- **Follow directions with a floor plan #0**: Asha cannot find a way; Asha looked around and did not find: green plant ([picture](failures/directions_True_0.jpg))
- **Follow directions with a floor plan #4**: 11.8 m away ([picture](failures/directions_True_4.jpg))
- **Follow directions with a floor plan #7**: 7.3 m away ([picture](failures/directions_True_7.jpg))
- **Follow directions without a floor plan #7**: 3.8 m away ([picture](failures/directions_False_7.jpg))
