# All Shaoxing test-set results, by run

Every result in this project on the same 1,978 Shaoxing test units, from **three separate runs**:

- **model_jinze** (`src/train_features.py`, `src/predict_test.py`): feature models; PRD B3. M_feat is the main feature model, M_HR the floor, LR and MLP secondary, RF and SVM exploratory (amendment 11).
- **model_simon (raw signal)** (`train_shaoxing_raw_models.py`, `results_shaoxing_raw/`): PRD B3 under amendment 7. M_raw (CNN) is the main raw model, MiniRocket secondary.
- **model_simon (features)** (`results_shaoxing_feature_models/`): the same 16 features and split, its own grids, model selection and copy of the test tables; a separate run, reported beside the others, decides nothing (amendment 12). GB is the same model family as M_feat.

The PRD §9 decision uses M_feat from model_jinze and M_raw from model_simon (raw signal) only (`model_comparison.md`, `decision.json`). R3 = mean recall of SI, AFIB, AFL. Intervals: paired, class-stratified bootstrap over test units, 2,000 resamples, seed 4400, the same resamples for every run.

## Test R3 (95% interval)

| Run | Model | 2 s | 4 s | 6 s | 8 s | 10 s |
|---|---|---|---|---|---|---|
| model_jinze | M_feat | 0.451 (0.401–0.501) | 0.647 (0.591–0.699) | 0.667 (0.617–0.715) | 0.723 (0.675–0.771) | 0.758 (0.710–0.803) |
| model_jinze | M_HR | 0.234 (0.187–0.280) | 0.265 (0.217–0.314) | 0.321 (0.270–0.370) | 0.326 (0.273–0.375) | 0.326 (0.272–0.378) |
| model_jinze | LR | 0.538 (0.488–0.592) | 0.665 (0.612–0.716) | 0.696 (0.647–0.746) | 0.732 (0.683–0.778) | 0.754 (0.705–0.800) |
| model_jinze | MLP | 0.485 (0.435–0.537) | 0.662 (0.611–0.712) | 0.723 (0.674–0.772) | 0.744 (0.697–0.792) | 0.771 (0.728–0.814) |
| model_jinze | RF | 0.441 (0.396–0.487) | 0.656 (0.604–0.705) | 0.684 (0.635–0.734) | 0.703 (0.655–0.753) | 0.762 (0.717–0.804) |
| model_jinze | SVM | 0.351 (0.320–0.384) | 0.590 (0.537–0.641) | 0.636 (0.584–0.687) | 0.667 (0.614–0.716) | 0.702 (0.653–0.750) |
| model_simon (raw signal) | M_raw | 0.734 (0.684–0.780) | 0.561 (0.515–0.608) | 0.625 (0.577–0.676) | 0.691 (0.642–0.740) | 0.734 (0.683–0.784) |
| model_simon (raw signal) | MiniRocket | 0.593 (0.544–0.643) | 0.654 (0.607–0.704) | 0.675 (0.625–0.726) | 0.690 (0.639–0.738) | 0.708 (0.658–0.759) |
| model_simon (features) | GB | 0.437 (0.390–0.484) | 0.642 (0.589–0.696) | 0.667 (0.617–0.715) | 0.721 (0.672–0.769) | 0.757 (0.709–0.804) |
| model_simon (features) | LR | 0.538 (0.488–0.592) | 0.665 (0.612–0.716) | 0.696 (0.647–0.746) | 0.732 (0.683–0.778) | 0.754 (0.705–0.800) |
| model_simon (features) | RF | 0.441 (0.396–0.488) | 0.616 (0.566–0.666) | 0.664 (0.614–0.711) | 0.684 (0.636–0.733) | 0.733 (0.686–0.777) |
| model_simon (features) | SVM | 0.568 (0.517–0.622) | 0.689 (0.636–0.742) | 0.717 (0.668–0.764) | 0.744 (0.697–0.790) | 0.774 (0.729–0.818) |
| model_simon (features) | PCA+KNN | 0.330 (0.296–0.367) | 0.472 (0.429–0.519) | 0.542 (0.494–0.594) | 0.552 (0.505–0.600) | 0.547 (0.498–0.596) |

## Test F1-3 (95% interval)

| Run | Model | 2 s | 4 s | 6 s | 8 s | 10 s |
|---|---|---|---|---|---|---|
| model_jinze | M_feat | 0.460 (0.413–0.507) | 0.649 (0.599–0.696) | 0.679 (0.632–0.723) | 0.723 (0.680–0.765) | 0.753 (0.713–0.793) |
| model_jinze | M_HR | 0.175 (0.145–0.205) | 0.191 (0.159–0.221) | 0.237 (0.205–0.269) | 0.220 (0.187–0.250) | 0.231 (0.198–0.263) |
| model_jinze | LR | 0.426 (0.392–0.460) | 0.560 (0.521–0.597) | 0.593 (0.555–0.629) | 0.628 (0.592–0.664) | 0.664 (0.626–0.701) |
| model_jinze | MLP | 0.432 (0.394–0.471) | 0.582 (0.543–0.622) | 0.637 (0.599–0.674) | 0.667 (0.631–0.705) | 0.698 (0.662–0.736) |
| model_jinze | RF | 0.462 (0.411–0.513) | 0.659 (0.609–0.701) | 0.684 (0.637–0.730) | 0.700 (0.656–0.743) | 0.740 (0.700–0.780) |
| model_jinze | SVM | 0.346 (0.306–0.386) | 0.637 (0.583–0.689) | 0.665 (0.616–0.712) | 0.684 (0.636–0.727) | 0.719 (0.675–0.761) |
| model_simon (raw signal) | M_raw | 0.503 (0.474–0.532) | 0.535 (0.489–0.582) | 0.617 (0.569–0.666) | 0.701 (0.656–0.743) | 0.718 (0.677–0.759) |
| model_simon (raw signal) | MiniRocket | 0.617 (0.571–0.662) | 0.687 (0.641–0.731) | 0.702 (0.657–0.746) | 0.710 (0.666–0.751) | 0.733 (0.686–0.777) |
| model_simon (features) | GB | 0.443 (0.395–0.488) | 0.644 (0.594–0.691) | 0.679 (0.632–0.723) | 0.724 (0.680–0.767) | 0.759 (0.717–0.800) |
| model_simon (features) | LR | 0.426 (0.392–0.460) | 0.560 (0.521–0.597) | 0.593 (0.555–0.629) | 0.628 (0.592–0.664) | 0.664 (0.626–0.701) |
| model_simon (features) | RF | 0.461 (0.409–0.513) | 0.623 (0.574–0.667) | 0.662 (0.613–0.707) | 0.688 (0.640–0.735) | 0.719 (0.676–0.761) |
| model_simon (features) | SVM | 0.447 (0.413–0.481) | 0.582 (0.543–0.621) | 0.630 (0.589–0.671) | 0.656 (0.616–0.695) | 0.645 (0.609–0.681) |
| model_simon (features) | PCA+KNN | 0.370 (0.323–0.417) | 0.530 (0.474–0.585) | 0.596 (0.540–0.650) | 0.591 (0.537–0.642) | 0.595 (0.539–0.645) |

## Test macro F1 (six classes)

| Run | Model | 2 s | 4 s | 6 s | 8 s | 10 s |
|---|---|---|---|---|---|---|
| model_jinze | M_feat | 0.650 | 0.780 | 0.807 | 0.836 | 0.855 |
| model_jinze | M_HR | 0.435 | 0.454 | 0.483 | 0.461 | 0.477 |
| model_jinze | LR | 0.526 | 0.696 | 0.720 | 0.755 | 0.784 |
| model_jinze | MLP | 0.610 | 0.731 | 0.766 | 0.790 | 0.811 |
| model_jinze | RF | 0.649 | 0.785 | 0.810 | 0.821 | 0.845 |
| model_jinze | SVM | 0.511 | 0.771 | 0.791 | 0.802 | 0.823 |
| model_simon (raw signal) | M_raw | 0.641 | 0.711 | 0.773 | 0.822 | 0.827 |
| model_simon (raw signal) | MiniRocket | 0.754 | 0.804 | 0.821 | 0.827 | 0.840 |
| model_simon (features) | GB | 0.639 | 0.776 | 0.807 | 0.836 | 0.860 |
| model_simon (features) | LR | 0.526 | 0.696 | 0.720 | 0.755 | 0.784 |
| model_simon (features) | RF | 0.649 | 0.761 | 0.796 | 0.814 | 0.834 |
| model_simon (features) | SVM | 0.540 | 0.716 | 0.754 | 0.770 | 0.762 |
| model_simon (features) | PCA+KNN | 0.540 | 0.687 | 0.726 | 0.722 | 0.728 |

## Test accuracy

| Run | Model | 2 s | 4 s | 6 s | 8 s | 10 s |
|---|---|---|---|---|---|---|
| model_jinze | M_feat | 0.793 | 0.884 | 0.906 | 0.925 | 0.934 |
| model_jinze | M_HR | 0.604 | 0.621 | 0.642 | 0.621 | 0.632 |
| model_jinze | LR | 0.594 | 0.796 | 0.817 | 0.848 | 0.874 |
| model_jinze | MLP | 0.735 | 0.840 | 0.863 | 0.882 | 0.895 |
| model_jinze | RF | 0.798 | 0.885 | 0.907 | 0.915 | 0.925 |
| model_jinze | SVM | 0.676 | 0.883 | 0.896 | 0.899 | 0.910 |
| model_simon (raw signal) | M_raw | 0.739 | 0.832 | 0.897 | 0.917 | 0.914 |
| model_simon (raw signal) | MiniRocket | 0.871 | 0.905 | 0.918 | 0.922 | 0.929 |
| model_simon (features) | GB | 0.790 | 0.879 | 0.906 | 0.924 | 0.936 |
| model_simon (features) | LR | 0.594 | 0.796 | 0.817 | 0.848 | 0.874 |
| model_simon (features) | RF | 0.797 | 0.872 | 0.902 | 0.913 | 0.924 |
| model_simon (features) | SVM | 0.592 | 0.811 | 0.851 | 0.859 | 0.846 |
| model_simon (features) | PCA+KNN | 0.714 | 0.831 | 0.847 | 0.844 | 0.852 |

## Development CV R3 (pooled OOF, selected configuration)

| Run | Model | 2 s | 4 s | 6 s | 8 s | 10 s |
|---|---|---|---|---|---|---|
| model_jinze | M_feat | 0.465 | 0.626 | 0.690 | 0.700 | 0.737 |
| model_jinze | M_HR | 0.265 | 0.285 | 0.326 | 0.344 | 0.350 |
| model_jinze | LR | 0.501 | 0.665 | 0.694 | 0.726 | 0.744 |
| model_jinze | MLP | 0.506 | 0.674 | 0.710 | 0.732 | 0.760 |
| model_jinze | RF | 0.421 | 0.638 | 0.691 | 0.702 | 0.759 |
| model_jinze | SVM | 0.353 | 0.588 | 0.635 | 0.665 | 0.696 |
| model_simon (raw signal) | M_raw | 0.687 | 0.739 | 0.760 | 0.771 | 0.774 |
| model_simon (raw signal) | MiniRocket | 0.553 | 0.620 | 0.622 | 0.667 | 0.667 |
| model_simon (features) | GB | 0.468 | 0.636 | 0.690 | 0.706 | 0.752 |
| model_simon (features) | LR | 0.501 | 0.665 | 0.694 | 0.726 | 0.744 |
| model_simon (features) | RF | 0.416 | 0.625 | 0.676 | 0.692 | 0.738 |
| model_simon (features) | SVM | 0.537 | 0.685 | 0.734 | 0.752 | 0.789 |
| model_simon (features) | PCA+KNN | 0.328 | 0.461 | 0.532 | 0.541 | 0.564 |

## Per-class test recall at 2 s and 10 s

| Run | Model | T | SR | SB | ST | SI | AFIB | AFL |
|---|---|---|---|---|---|---|---|---|
| model_jinze | M_feat | 2 s | 0.729 | 0.919 | 0.865 | 0.215 | 0.750 | 0.386 |
| model_jinze | M_feat | 10 s | 0.937 | 0.981 | 0.946 | 0.810 | 0.952 | 0.511 |
| model_jinze | M_HR | 2 s | 0.485 | 0.888 | 0.779 | 0.228 | 0.087 | 0.386 |
| model_jinze | M_HR | 10 s | 0.430 | 0.916 | 0.808 | 0.430 | 0.171 | 0.375 |
| model_jinze | LR | 2 s | 0.414 | 0.616 | 0.721 | 0.468 | 0.680 | 0.466 |
| model_jinze | LR | 10 s | 0.825 | 0.938 | 0.862 | 0.823 | 0.882 | 0.557 |
| model_jinze | MLP | 2 s | 0.578 | 0.870 | 0.827 | 0.329 | 0.683 | 0.443 |
| model_jinze | MLP | 10 s | 0.882 | 0.955 | 0.878 | 0.873 | 0.882 | 0.557 |
| model_jinze | RF | 2 s | 0.737 | 0.920 | 0.837 | 0.190 | 0.815 | 0.318 |
| model_jinze | RF | 10 s | 0.921 | 0.970 | 0.933 | 0.835 | 0.949 | 0.500 |
| model_jinze | SVM | 2 s | 0.403 | 0.792 | 0.824 | 0.013 | 0.837 | 0.205 |
| model_jinze | SVM | 10 s | 0.868 | 0.977 | 0.920 | 0.696 | 0.955 | 0.455 |
| model_simon (raw signal) | M_raw | 2 s | 0.463 | 0.864 | 0.712 | 0.608 | 0.787 | 0.807 |
| model_simon (raw signal) | M_raw | 10 s | 0.863 | 0.964 | 0.981 | 0.582 | 0.927 | 0.693 |
| model_simon (raw signal) | MiniRocket | 2 s | 0.795 | 0.959 | 0.939 | 0.291 | 0.896 | 0.591 |
| model_simon (raw signal) | MiniRocket | 10 s | 0.893 | 0.988 | 0.958 | 0.494 | 0.972 | 0.659 |
| model_simon (features) | GB | 2 s | 0.721 | 0.915 | 0.865 | 0.165 | 0.761 | 0.386 |
| model_simon (features) | GB | 10 s | 0.948 | 0.981 | 0.942 | 0.797 | 0.952 | 0.523 |
| model_simon (features) | LR | 2 s | 0.414 | 0.616 | 0.721 | 0.468 | 0.680 | 0.466 |
| model_simon (features) | LR | 10 s | 0.825 | 0.938 | 0.862 | 0.823 | 0.882 | 0.557 |
| model_simon (features) | RF | 2 s | 0.745 | 0.911 | 0.830 | 0.177 | 0.829 | 0.318 |
| model_simon (features) | RF | 10 s | 0.918 | 0.973 | 0.939 | 0.823 | 0.955 | 0.420 |
| model_simon (features) | SVM | 2 s | 0.548 | 0.479 | 0.782 | 0.456 | 0.772 | 0.477 |
| model_simon (features) | SVM | 10 s | 0.762 | 0.893 | 0.840 | 0.873 | 0.904 | 0.545 |
| model_simon (features) | PCA+KNN | 2 s | 0.447 | 0.906 | 0.830 | 0.063 | 0.744 | 0.182 |
| model_simon (features) | PCA+KNN | 10 s | 0.704 | 0.954 | 0.926 | 0.418 | 0.961 | 0.261 |
