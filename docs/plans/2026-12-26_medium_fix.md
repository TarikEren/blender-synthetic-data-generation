# Plan: Medium severity issues

This plan is for the Medium section of
`docs/reviews/2026-12-25_review.md`.

This document uses the ASD-STE100 rules
(Simplified Technical English).

## 1. Status

| ID | Problem                         | Status |
|----|---------------------------------|--------|
| M1 | A failure looks like a success  | Done   |
| M2 | Error recovery does not operate | Done   |
| M3 | A failed render stops the split | Done   |
| M4 | The used memory increases       | Done   |
| M5 | New images replace old images   | Done   |
| M6 | Correct ratios are refused      | Done   |
| M7 | Few devices and versions        | Done   |
| M8 | Label calculation is slow       | Done   |

Commit `f0f2126` corrected M8.

Sections 2 to 10 give the initial plan. They
show the condition before the work.

## 2. M1: show failures

### Problem
The program always reports that it made all the
images. The exit code is always 0. If there are
no textures, the program adds no objects and
each image fails.

### Solution
1. Count the images that the program made.
2. Write the count and the failed image numbers
   to the log.
3. If one or more images fail, complete the
   split. Then set the exit code to 1.
4. If all the images fail, do not do the split.
   Set the exit code to 1.
5. If there are no models, stop before the
   first image.
6. If there are no textures, show a warning.
   Use a plain ground and add the objects.
7. Do not ignore `FileNotFoundError` in
   `generate_image`.

## 3. M2: remove unused recovery code

### Problem
`recover_from_error` looks for three error
types. No code causes these errors. The second
start with default values also never occurs.

### Solution
1. Remove `recover_from_error`.
2. Remove `SceneError` and `ResourceError`.
3. Remove the second start with default values.
4. Use `RenderingError` for failed renders.

`generate_image` clears the scene before and
after each image. Thus, one failed image has no
effect on the subsequent image.

## 4. M3: write the label last

### Problem
The program writes the label before it renders
the image. If the render fails, the label has
no image. Then `--split` stops.

### Solution
1. Calculate the labels.
2. Render the image.
3. Make sure that the image file is available.
4. Write the label file.
5. If step 4 fails, remove the image.

## 5. M4: release the memory

### Problem
Each image adds 9 textures and 1 camera to the
memory. The program does not remove them. It
also loads the same material 9 times.

### Solution
1. Load the ground material one time for each
   image. Use it on all 9 planes.
2. In `clear_scene`, remove all data that has
   no user. Use `bpy.data.orphans_purge`.

In a test, this function removed all the
textures and cameras that remained.

## 6. M5: keep old images

### Problem
The first image number is always 0. A second
run replaces the images from the first run.

### Solution
1. Find the highest number in the image folder
   and in the label folder.
2. If there is no `--starting-filename`, start
   at the subsequent number.
3. If there is a `--starting-filename`, examine
   all the numbers for the run. If a file has
   one of these numbers, stop before the first
   image.

To make an image again, first remove the old
image and its label.

## 7. M6: accept correct ratios

### Problem
Computers cannot keep some decimal numbers
fully accurately. Python 3.11 calculates
0.7 + 0.2 + 0.1 as 0.9999999999999999. The
program then refuses the ratios.

### Solution
Use `math.isclose` to compare the sum with 1.

## 8. M7: more devices and versions

### Problem
- The program uses only CUDA devices.
- Blender 5.0 does not have some compositor
  functions that the program uses. It also does
  not have `use_denoising_prefilter` and
  `feature_set`.
- The README gives an incorrect minimum
  version.

### Solution
1. Add the list `compute_types` to
   `config.py`. The sequence is CUDA, OPTIX,
   HIP, METAL, ONEAPI.
2. Use the first type that has a device.
3. If there is no such device, use the CPU and
   show a warning.
4. Remove the compositor code and these two
   settings. Tests showed that they do not
   change the image.
5. If the Blender version is before 3.3, stop
   and show the necessary version.
6. Correct the version in the README.

CUDA stays first. Thus, the program continues
to use the same device on current computers.

## 9. Tests

Add `tests/test_generation.py`. Use a temporary
folder and very small images.

| Test | ID | Correct result               |
|------|----|------------------------------|
| C1   | M1 | No textures: images have     |
|      |    | objects and labels           |
| C2   | M1 | No models: the run stops     |
| C3   | M1 | One failure: an error, but   |
|      | M3 | the split is complete        |
| C4   | M1 | All fail: an error and no    |
|      |    | split                        |
| C5   | M4 | Data in memory is constant   |
| C6   | M5 | A second run adds images     |
| C7   | M5 | A used number stops the run  |
| C8   | M6 | 0.7, 0.2, 0.1 is accepted    |
| C9   | M7 | The first available device   |
|      |    | is used, or the CPU          |

Do all the tests with Blender 4.5, 5.0 and 5.3.

## 10. Sequence of work

1. Do M3, M1 and M2. They change the same code.
2. Do M4 and M7. They change the scene code.
3. Do M5 and M6.
4. Write the tests. Make sure that they fail
   with the old code and pass with the new
   code.
5. Correct the README.
