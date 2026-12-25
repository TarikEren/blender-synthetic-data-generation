# Plan: critical dataset fixes

Covers items 1-3 of
`docs/reviews/2026-12-25_review.md`.

**Goal:** `--split` always produces a dataset
that YOLO can load, with correct class names
and no image in more than one split.

| Item | Problem             | Status         |
|------|---------------------|----------------|
| 1    | Swapped class names | Done           |
| 2    | Broken `data.yaml`  | Done           |
| 3    | Leaking splits      | Done           |

## Item 1: stable class list

Implemented separately. This plan relies on the
following:

- `classes.txt` holds one class name per line.
- The line position is the class ID.
- New classes are only added at the end.
- `create_yolo_yaml` receives the full list,
  including classes with no models left.

### Existing datasets
Old labels may use a different ID order. The
new list cannot detect this by itself.

1. Open a few old images and their labels.
2. Work out which class each ID stands for.
3. Write `classes.txt` in that order before
   generating anything new.
4. If batches used different orders, their
   labels must be remapped or regenerated.

## Item 2: valid `data.yaml`

Change `create_yolo_yaml` in
`utils/dataset_utils.py` to write:

```yaml
train: images/train
val: images/val
test: images/test

names:
  0: "aircraft"
  1: "helicopter"
```

- **Leave out `path`.** Ultralytics then uses
  the folder containing `data.yaml`, so the
  dataset can be moved. This replaces the
  absolute path suggested in the review.
- **Indent with spaces.** YAML rejects tabs.
- **Quote names** with `json.dumps`. Otherwise
  a class called `no` or `1` is not read as
  text.
- **Write UTF-8** explicitly.

No new dependency is needed.

## Item 3: no leaks between splits

### 3a. Check the input first
In `split_images`, before copying anything:

- Compare image and label names, not counts.
  Equal counts can hide mismatched files.
- List the unmatched files in the error.
- Stop if val would be empty, because YOLO
  needs it. With 0.8/0.1/0.1 that means fewer
  than 10 images. Suggest generating more.

### 3b. Make the split repeatable
- Sort the images before shuffling. Folder
  order varies, so the seed alone is not
  enough.
- Use `random.Random(seed)` so the global
  random state is left alone.

### 3c. Build fresh, then swap
1. Build everything in `dataset.tmp/`.
2. Check it (see 3d).
3. Rename `dataset/` to `dataset.old/`.
4. Rename `dataset.tmp/` to `dataset/`.
5. Delete `dataset.old/`.

A failure before step 3 leaves the current
dataset untouched. If step 4 fails, rename
`dataset.old/` back. Old YOLO `.cache` files
disappear with the old folder.

**Protect files we did not create.** Before
step 1, look for any file in `dataset/` that
the generator cannot recreate. If any exist,
stop and list them. They could be real photos
or trained weights.

At startup, a leftover `dataset.tmp/` can be
removed. If `dataset.old/` is left over, stop
and report it: it may be the only good copy.

### 3d. Check the result
Before the swap, confirm that:

- no image name is in two splits
- every image has a label
- every label ID exists in the class list

### Code changes
- `create_dataset_paths` takes the target
  folder instead of a hardcoded `./dataset`.
- One new function, `build_dataset`, runs
  steps 3a-3d. `main.py` calls only that.
- `dataset/` and its `.tmp` and `.old` folders
  are added to `.gitignore`.

## Known limit
Adding images reshuffles the splits. An image
used to train an older model can land in the
new val or test split. Each dataset is clean,
but **do not compare an old model on a new
split**. Fixing that needs saved split
assignments, which is left out of this plan.

## Tests
These need no Blender. `dataset_utils.py` must
be loaded without `utils/__init__.py`, which
imports `bpy`.

- [x] `data.yaml` parses, and IDs map to the
      right names, including `no` and `1`.
- [x] Every path in it exists.
- [x] The dataset still resolves after being
      moved to another folder.
- [x] Split 100 images, then 200: no overlap,
      and exactly 200 images in total.
- [x] Same input and seed: same split.
- [x] Mismatched names stop with a clear error.
- [x] A failed build keeps the old dataset.
- [x] An unknown file in `dataset/` stops the
      run and is not deleted.
- [x] A label ID outside the list is rejected.

Final check: load the result in Ultralytics and
train one epoch on a small set.

## Order of work
1. Item 1 lands and is reviewed.
2. Item 2, with its tests.
3. Items 3a and 3b.
4. Items 3c and 3d, then `.gitignore`.
5. Final check in Ultralytics.
