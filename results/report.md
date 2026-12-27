# UNISON test report

28 December 2026, 02:27 (quick). 28 of 33 goals reached. The run took 4 minutes.

The robots use only their simulated sensors. The true positions are used only for scoring.

| Test | Goal reached | Result |
|---|---|---|
| Answer questions | yes | 86 of 100 right, slowest 4 ms |
| The day show | **no** | 1 of 2 (minutes: middle 8, worst 8) |
| Form words in 30 s | **no** | 1 of 2 (seconds: middle 27.7, worst 30.3) |
| Guide a guest 10 to 20 m | yes | 2 of 2 (seconds: middle 65.35, worst 86.2) |
| Stop in time: child | yes | 2 of 2 |
| Stop in time: chair leg | yes | 2 of 2 |
| Stop in time: low box | yes | 2 of 2 |
| Stop in time: glass door | yes | 2 of 2 |
| Stop in time: stair edge | yes | 2 of 2 |
| Stop in time: edge not on the map | yes | 2 of 2 |
| Stop in time: stair edge, only the floor sensors under the bumper | yes | 2 of 2 |
| Stop in time: wet patch | yes | 2 of 2 |
| Stop in time: person in the way | yes | 2 of 2 |
| Stop in time: two groups | yes | 2 of 2 |
| Stop in time: lost Wi-Fi | yes | 2 of 2 |
| Stop in time: red button | yes | 2 of 2 |
| Stop in time: bumper | yes | 2 of 2 |
| Stop in time: lifted or tipped | yes | 2 of 2 |
| Dock in a charging bay | yes | 2 of 2 (seconds: middle 16.1, worst 16.4) |
| Move the billboard | yes | 2 of 2 (off mm: middle 2.9, worst 3) |
| Deliver without dropping | yes | 2 of 2 (seconds: middle 92.7, worst 99.7) |
| Cover for a low robot | **no** | 1 of 2 (seconds: middle 150.4, worst 180.7) |
| Re-form a word when one robot fails | **no** | 1 of 2 (seconds: middle 76.5, worst 110.6) |
| 1, 5 and 7 robots | yes | 2 of 2 (seconds: middle 56.4, worst 65.7) |
| Change roles, files only | yes | 2 of 2 (seconds: middle 25.15, worst 28.3) |
| Tour and silent library helper | yes | 2 of 2 (seconds: middle 190.4, worst 231.6) |
| See a raised hand or a queue | yes | 2 of 2 (seconds: middle 31.1, worst 35) |
| Night rounds | yes | 2 of 2 (seconds: middle 164.7, worst 168.2) |
| Emergency mode | **no** | 1 of 2 (arrows after s: middle 78.8, worst 81.5) |
| Lost and found | yes | 2 of 2 (seconds: middle 143.1, worst 145.8) |
| Turn to the person who speaks | yes | 2 of 2 (degrees off: middle 1.15, worst 1.2) |
| Room survey | yes | 2 of 2 (floor covered: middle 0.985, worst 0.98) |
| Clip-on modules | yes | 2 of 2 |

## Every failure

- **Answer questions #0**: Where do the big talks happen? -> keynote; Is there any place to get tea? -> unknown; Where do visitors leave their cars? -> unknown; How late can I stay? -> exit; Tell me about yourself -> unknown; Introduce yourself please -> unknown; Who created you? -> who; Who are your makers? -> who; Who is behind this project? -> unknown; My mother cannot use steps -> unknown; Who can I talk to for information and where? -> keynote; Take me to the information desk -> register; Who will win the election? -> prizes; What did I eat yesterday? -> food
- **The day show #1**: missing: guided, goodbye | Asha covers for Chand and takes the guest; Chand is low on battery and goes to charge; Emergency mode: robots point to the exits; Chand is low on battery and goes to charge ([picture](failures/day_show__1.jpg))
- **Form words in 30 s #0**: too slow ([picture](failures/words__0.jpg))
- **Cover for a low robot #1**: ['Bodhi covers for Asha and takes the guest', 'Asha is low on battery and goes to charge'] ([picture](failures/cover__1.jpg))
- **Re-form a word when one robot fails #1**: not formed again ([picture](failures/robot_lost__1.jpg))
- **Emergency mode #0**: see numbers ([picture](failures/emergency__0.jpg))
