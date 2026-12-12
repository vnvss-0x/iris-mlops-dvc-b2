import json
from pathlib import Path

import joblib
import pandas as pd
import yaml
from sklearn.metrics import accuracy_score, classification_report


def load_params(params_path: Path):
    with open(params_path, "r") as f:
        params = yaml.safe_load(f)
    return params


def main():
    params = load_params(Path("params.yaml"))
    train_params = params["train"]
    paths = params["paths"]

    data_path = Path(paths["data"])
    model_path = Path(paths["model"])
    metrics_eval_path = Path(paths["metrics_eval"])
    class_metrics_path = Path("metrics") / "class_metrics.json"

    metrics_eval_path.parent.mkdir(parents=True, exist_ok=True)
    class_metrics_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Chargement des données complètes
    df = pd.read_csv(data_path)
    target_col = train_params["target_col"]

    X = df.drop(columns=[target_col])
    y = df[target_col]

    # 2. Chargement du modèle
    clf = joblib.load(model_path)

    # 3. Prédictions & métriques
    y_pred = clf.predict(X)
    acc_full = accuracy_score(y, y_pred)
    report_dict = classification_report(y, y_pred, output_dict=True)

    # 4. Construction des métriques par classe (pour DVC plots)
    class_metrics = []
    for class_label, values in report_dict.items():
        if class_label in ["accuracy", "macro avg", "weighted avg"]:
            continue
        class_metrics.append(
            {
                "class": str(class_label),
                "precision": float(values.get("precision", 0.0)),
                "recall": float(values.get("recall", 0.0)),
                "f1": float(values.get("f1-score", 0.0)),
                "support": int(values.get("support", 0)),
            }
        )

    # 5. Sauvegarde des métriques globales
    metrics_eval = {
        "accuracy_full_data": float(acc_full),
        "n_classes": int(len(class_metrics)),
    }
    with open(metrics_eval_path, "w") as f:
        json.dump(metrics_eval, f, indent=4)

    # 6. Sauvegarde des métriques par classe
    with open(class_metrics_path, "w") as f:
        json.dump(class_metrics, f, indent=4)

    print(f"Métriques d'évaluation globales dans: {metrics_eval_path}")
    print(f"Métriques par classe dans: {class_metrics_path}")
    print(f"Accuracy (données complètes): {acc_full:.4f}")


if __name__ == "__main__":
    main()
