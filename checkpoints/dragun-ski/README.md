# Dragun ski walker

Start with the locked-tail, pitch-feedback controller in `ski-pitch-yield.py`. This checkpoint contains the standalone inert robot and measured simulation results. The goal is repeatable forward steps from rest across physics rates and small changes in starting state.

![Neutral and sideways starts with measured blade loads](reference/starts.gif)

## Reproduce the walk

Use Windows Isaac Sim 6.1.0. The reference machine used an RTX 3060 (12 GB). The stage has no external asset dependencies. Its smoothed ski geometry represents an approximately 100 mm cut with rubber on the underside and edges. The robot mass of about 350 g, rubber properties and drive response are model inputs. Physical ski, clamp and actuator measurements are still needed.

From Windows Command Prompt, with this directory as the working directory, copy the inputs into a fresh scratch directory on a Windows-accessible drive. Choose a new directory for each comparison because the native scripts write beside themselves.

```bat
mkdir scratch
copy planted-locked.usdc scratch
copy ski-*.py scratch
cd scratch
D:\isaacsim\python.bat ski-pitch-yield.py
```

Adjust the Isaac installation path for your machine. Opening the USD alone shows the starting crouch. Running the script simulates the motion. The baseline runs at 1,920 and 3,840 physics steps per second. To reproduce the two-start endurance comparison, run the following in the same scratch directory. The scorer uses standard Python 3.

```bat
D:\isaacsim\python.bat ski-yield-long.py
python ..\score.py ski-yield-long .
```

For the most recent experiment, replace `ski-yield-long` with `ski-speed-support` in both commands. Pose samples are recorded at 120 Hz. Each run also writes a physics-step trace. Keep scratch outputs out of Git. Archive evidence worth retaining before cleaning scratch.

## What has been demonstrated

At 3,840 Hz, the neutral endurance run produced 28 alternating loaded landings before the 18° tilt cutoff at 2.158 s. Ten consecutive right-to-right cycles advanced the pelvis and both fixed ski markers. A +1 mm/s initial lateral velocity reduced that to 14 landings and two consecutive forward cycles, with cutoff at 1.446 s. The 1,920 Hz baseline produced eight landings and zero forward cycles. The nominal walk drifts sideways and eventually falls. Each run has a free pelvis after initialization.

The two `reference/*-scores.json` files preserve the event times and per-cycle travel. Positive X is forward. Cycle displacements are in millimeters, ordered left marker, right marker, pelvis. The scorer stops at the first recorded unintended contact, tilt threshold or trace end. A trace ending at its scheduled horizon does not establish fall time.

## Where to continue

1. Reproduce the two-start scores before editing the controller. Preserve the neutral launch and compare runs over equal time windows.
2. Inspect the attempted right stance hip correction in `ski-speed-support.py`. On the archived perturbed trace its velocity rule would request approximately 0.47° at the fifth right reload, but both native runs recorded zero applied target change and their physics rows matched the controls throughout 1.75 s. Log the latched request, current load, gated target and pre/post-clipping target separately before changing the gain. The experiment has not established whether an achieved correction would help.
3. Check the perturbed handover around 0.985–1.084 s. The COM was still moving forward at the first right landing and had reversed by left reload. Compare actual clearance, loaded slip and both floor markers through the next right landing. Validate a promising controller at both rates, then use a fresh start outside this pair.

The simulation is paused as a work item. No live process or access to the original machine's run archive is required to resume from this checkout.
