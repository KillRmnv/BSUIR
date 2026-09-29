# Statistical Analysis and Data Processing (СОИВ) Repository

This repository contains Python scripts for statistical analysis and data processing tasks, including weather classification, weather regression analysis, clustering analysis, and student habits analysis, plus a test assignment (`test_task/`): a small research on a sales dataset with a one-quarter forecast.

## Contents

- `3.py` - Weather classification script
- `4.py` - Weather clustering analysis script  
- `1/lab1.py` - Student habits and performance analysis script (dataset bundled as `1/student_habits_performance.csv`)
- `2/статка/2.py` - Weather regression analysis script, write-up in `2/статка/report.md`
- `test_task/` - Test assignment: sales data research, see the dedicated section below
- `Глоссарий_СОИВ.doc` - Glossary of terms for the СОИВ course
- Supporting PDF documents (laboratory works, methodological guides, textbook)
- `venv/`, `.venv/` - Python 3.14.7 virtual environments (gitignored)

## Script Descriptions

### 3.py - Weather Classification

**Purpose:** Classifies weather conditions based on meteorological data.

**Dataset:** Weather prediction dataset from Kaggle (ananthr1/weather-prediction)

**Methods Used:**
- Decision Tree Classifier (default parameters)
- K-Nearest Neighbors Classifier (n_neighbors=5)
- Logistic Regression (max_iter=1000, solver='lbfgs', multi_class='auto')
- Gaussian Naive Bayes (default parameters)

**Preprocessing Steps:**
- Handling missing values and outliers using IQR method
- Creating seasonal features from date column
- Filling missing categorical values with mode
- Feature engineering: temperature differences, lag features, change indicators
- Standard scaling and KNN imputation for missing values
- Label encoding for categorical variables and target variable

**Evaluation:**
- Stratified K-Fold cross-validation (n_splits=5)
- Metrics: Accuracy, Precision, Recall, F1-score, ROC-AUC
- Confusion matrices and classification reports
- Model comparison visualization

### 4.py - Weather Clustering Analysis

**Purpose:** Performs clustering analysis on weather data to identify natural groupings.

**Dataset:** Same weather prediction dataset as in 3.py

**Methods Used:**
- PCA for dimensionality reduction (retaining 90% variance)
- KMeans Clustering (n_clusters=5, random_state=42, n_init=10)
- Agglomerative Clustering (n_clusters=5, linkage='ward')
- DBSCAN (eps=1.48, min_samples=10)

**Preprocessing Steps:**
- Similar to 3.py: outlier removal, seasonal features, missing value handling
- Feature engineering: temperature differences, lag features, change indicators
- Standard scaling

**Evaluation:**
- Internal metrics: Silhouette score, Davies-Bouldin index, Calinski-Harabasz index
- External metrics (using weather labels): Adjusted Rand Index, Normalized Mutual Information
- Visualizations: Elbow method, dendrogram, k-distance graph, cluster scatter plots

### 2/статка/2.py - Weather Regression Analysis

**Purpose:** Predicts numerical weather variables (temperature, precipitation, wind) using regression models.

**Dataset:** Weather prediction dataset from Kaggle (ananthr1/weather-prediction)

**Methods Used:**
- Linear Regression (with StandardScaler pipeline)
- Polynomial Regression (degree=2 and degree=3, with StandardScaler pipeline)
- Ridge Regression (alpha=1.0, with StandardScaler pipeline)
- Lasso Regression (alpha=0.01, with StandardScaler pipeline)
- Random Forest Regressor (n_estimators=100, random_state=42)
- Gradient Boosting Regressor (n_estimators=100, random_state=42)

**Preprocessing Steps:**
- Handling missing values and outliers using IQR method
- Creating seasonal features from date column
- One-hot encoding of categorical variables (weather, season)
- Feature engineering: temperature differences, lag features, change indicators, interaction terms
- Standard scaling of numerical features

**Evaluation:**
- K-Fold cross-validation (n_splits=5, shuffle=True)
- Metrics: Mean Absolute Error (MAE), Root Mean Squared Error (RMSE), R²
- Feature importance analysis using Gradient Boosting model
- Comparative visualization of model performance across different target variables

### 1/lab1.py - Student Habits Analysis

**Purpose:** Analyzes relationships between student habits, lifestyle factors, and academic performance.

**Dataset:** Student habits performance dataset (student_habits_performance.csv)

**Methods Used:**
- Pearson correlation analysis
- Linear regression visualization
- Group-based aggregation and comparison
- Distribution analysis

**Analysis Performed:**
- Correlation between sleep hours and attendance percentage
- Correlation between study hours and mental health rating
- Correlation between attendance and exam scores
- Correlation between study hours and exam scores
- Correlation between exercise frequency and mental health rating
- Correlation between social media usage and sleep hours
- Exam score analysis by parental education level
- Exam score analysis by gender
- Activity distribution by gender (part-time job, extracurricular participation)
- Diet quality vs mental health rating analysis

**Visualizations:**
- Boxplots for outlier detection
- Regression plots with correlation coefficients
- Bar plots for group comparisons
- Histograms for distribution analysis
- Heatmaps for correlation matrices and contingency tables

## test_task - Test Assignment

**Task** (`test_task/TASK.md`): analyze the bundled sales file
(`test_task/Dataset Test - Dataset.csv`, 116,342 rows, 2023-08-01 -> 2024-07-31), extract
as much information as possible from it into a short research write-up, forecast sales one
quarter ahead, and deliver the result as a Jupyter Notebook converted to PDF.

**Scripts** (run in this order):

- `test_task/eda.py` - enrichment with derived features (weekday/season/holiday flags,
  gross and net revenue/profit), exploratory data analysis, correlation analysis
  (Pearson, Spearman, Kendall, chi-squared, partial correlations) and mutual information.
- `test_task/cluster.py` - clustering: KMeans, DBSCAN and hierarchical clustering with
  internal metrics (silhouette, Davies-Bouldin, Calinski-Harabasz), external metrics
  against the data labels (ARI, NMI), PCA, elbow/dendrogram/k-distance plots.
- `test_task/hidden.py` - feature importance for regression (net revenue/profit) and
  classification (returned orders) using Random Forest, HistGradientBoosting and XGBoost;
  MDI, permutation importance and PDP/ICE; dimensionality reduction with PCA, t-SNE and UMAP.
- `test_task/forecast.py` - daily forecast over a 92-day quarter (2024-08-01 -> 2024-10-31):
  naive baselines, 7-day moving average, XGBoost/HistGradientBoosting gradient boosting,
  Prophet, Holt-Winters and SARIMAX, evaluated with a rolling-origin backtest (WAPE, MAE).
- `test_task/build_notebook.py` - assembles `test_task/research.ipynb`: markdown cells from
  `test_task/NOTES.md` plus the code cells (raw-file parser cell and the four scripts above),
  validated with `nbformat`.

**Other files** in `test_task/`:

- `NOTES.md` - research notes: data format, assumptions, observations, per-script sections
- `FIX.md` - list of review fixes applied to the analysis
- Generated artifacts: `research.ipynb`, `research_executed.ipynb`, `research.pdf`
  (the deliverable), intermediate CSVs (`dataset_parsed.csv`, `dataset_enriched.csv`,
  `monthly.csv`, `quarterly.csv`, `orders.csv`, `cluster_*.csv`, `hidden_*.csv`,
  `forecast*.csv`), run logs, and figures written to `test_task/figs/`

## Requirements

The scripts require the following Python libraries:
- pandas
- numpy
- matplotlib
- seaborn
- scikit-learn
- kagglehub
- scipy

`test_task/` additionally requires: xgboost, statsmodels, prophet, umap-learn, nbformat.

## Usage

Run everything from the `StatOIV/` directory with a virtual environment activated
(Python 3.14.7). Prefer `.venv`: it has the complete dependency set (labs + `test_task`,
including kagglehub), while `venv` has only the base lab stack:

```bash
source .venv/bin/activate      # or: source venv/bin/activate

python 3.py
python 4.py
python 2/статка/2.py
python 1/lab1.py
```

`test_task` pipeline (eda.py produces `dataset_enriched.csv` used by the other scripts,
cluster.py adds `clusters.csv` used by hidden.py):

```bash
python test_task/eda.py
python test_task/cluster.py
python test_task/hidden.py
python test_task/forecast.py
python test_task/build_notebook.py
```

Lab scripts download the weather dataset from Kaggle automatically (kagglehub) where
applicable; `build_notebook.py` writes `test_task/research.ipynb`.

## Notes

- All scripts include data preprocessing pipelines
- Lab scripts (`3.py`, `4.py`, `2/статка/2.py`, `1/lab1.py`) display plots during execution
- `test_task` scripts are headless (matplotlib Agg backend): figures are saved to
  `test_task/figs/`, tables to CSV files, metrics are printed to the console
- Results are printed to console including metrics and analysis summaries
- The weather datasets (3.py, 4.py, and 2/статка/2.py) use the same source for comparable analysis