"""
Management command to train a disease prediction model using RandomForestClassifier.

Workflow:
1. Loads dataset from prediction/data/symptom_disease.csv without modifying the CSV.
2. Drops any unnamed columns.
3. Filters rows to the 12 selected diseases mapped to hospital specializations.
4. Keeps only symptom columns that have a value of 1 at least once for those diseases.
5. Performs an 80/20 train/test split with random_state=42.
6. Trains a RandomForestClassifier(random_state=42).
7. Prints accuracy on the test split.
8. Saves the trained model and the ordered symptom list under prediction/model/.
"""

import json
import os
import joblib
import pandas as pd
from django.conf import settings
from django.core.management.base import BaseCommand
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split

from prediction.services import (
    DISEASE_SPECIALIZATION_MAP,
    MODEL_DIR,
    MODEL_PATH,
    SYMPTOMS_PATH,
    reset_model_cache,
)


class Command(BaseCommand):
    help = "Train the RandomForestClassifier disease prediction model and save artifacts."

    def handle(self, *args, **options):
        csv_path = os.path.join(settings.BASE_DIR, 'prediction', 'data', 'symptom_disease.csv')
        if not os.path.exists(csv_path):
            self.stderr.write(self.style.ERROR(f"Dataset file not found at: {csv_path}"))
            return

        self.stdout.write(self.style.NOTICE(f"Loading dataset from {csv_path}..."))
        df = pd.read_csv(csv_path)

        # 1. Drop any unnamed columns without modifying the original CSV
        unnamed_cols = [c for c in df.columns if 'Unnamed' in c]
        if unnamed_cols:
            self.stdout.write(f"Dropping unnamed column(s): {unnamed_cols}")
            df = df.drop(columns=unnamed_cols)

        # Clean whitespace in prognosis column (e.g. 'Hypertension ' has a trailing space in CSV)
        df['prognosis'] = df['prognosis'].str.strip()

        # 2. Filter rows to the 12 selected diseases
        target_diseases = list(DISEASE_SPECIALIZATION_MAP.keys())
        filtered_df = df[df['prognosis'].isin(target_diseases)].copy()

        # 3. Keep only symptom columns that are 1 at least once for the chosen diseases
        symptom_columns = [
            col for col in filtered_df.columns
            if col != 'prognosis' and filtered_df[col].sum() > 0
        ]

        self.stdout.write(
            f"Filtered dataset: {len(filtered_df)} rows for {len(target_diseases)} diseases."
        )
        self.stdout.write(f"Active symptom columns: {len(symptom_columns)}")

        X = filtered_df[symptom_columns]
        y = filtered_df['prognosis']

        # 4. 80/20 train/test split with random_state=42
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42
        )

        # 5. Train RandomForestClassifier
        self.stdout.write("Training RandomForestClassifier (random_state=42)...")
        clf = RandomForestClassifier(random_state=42)
        clf.fit(X_train, y_train)

        # 6. Evaluate accuracy on test split
        y_pred = clf.predict(X_test)
        acc = accuracy_score(y_test, y_pred)
        self.stdout.write(
            self.style.SUCCESS(f"Test split accuracy: {acc:.4f} ({acc * 100:.2f}%)")
        )

        # 7. Save model and ordered symptom list under prediction/model/
        os.makedirs(MODEL_DIR, exist_ok=True)

        joblib.dump(clf, MODEL_PATH)
        joblib.dump(symptom_columns, SYMPTOMS_PATH)

        # Also save JSON for easy inspection and debugging
        symptoms_json_path = os.path.join(MODEL_DIR, 'symptoms.json')
        with open(symptoms_json_path, 'w') as f:
            json.dump(symptom_columns, f, indent=2)

        reset_model_cache()

        self.stdout.write(
            self.style.SUCCESS(
                f"Successfully saved model to '{MODEL_PATH}' and {len(symptom_columns)} symptoms to '{SYMPTOMS_PATH}'."
            )
        )
