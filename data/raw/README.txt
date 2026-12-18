Put public CSV files here, then run:
  python -m scripts.build_dataset
  python -m scripts.train_type_model

Any CSV works if it has a text column whose name contains
"narrative", "description", "job", "text", "problem" or "work".

Recommended first source: OSHA Severe Injury Reports (US Department of Labor, public data)
  https://www.osha.gov/severe-injury-reports  ->  "Download the full SIR data set"
Unzip it and place the CSV in this folder.

Keep raw data out of Git (it is large). .gitignore already excludes this folder's CSVs.
