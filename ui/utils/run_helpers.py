import pandas as pd

EVAL_TYPE_LABELS = {
    "exact_match": "Exact Match",
    "semantic_match": "Semantic Match",
    "llm_judge": "LLM as a Judge",
}


def format_eval_type(value: str) -> str:
    return EVAL_TYPE_LABELS.get(value, str(value).replace("_", " ").title())


def prettify_column_name(name: str) -> str:
    if not name:
        return name
    return str(name).replace("_", " ").strip().title()


def prettify_dataframe_columns(df: pd.DataFrame) -> pd.DataFrame:
    renamed = {col: prettify_column_name(col) for col in df.columns}
    return df.rename(columns=renamed)


def format_run_label(r: dict, datasets: dict) -> str:
    """
    r: run record dict
    datasets: {dataset_id: dataset_name} lookup dict, fetched once and passed in
    """
    dataset_name = datasets.get(r.get("dataset_id"), "unknown_dataset")
    model = r.get("model_name") or r.get("model", "unknown_model")
    eval_type = format_eval_type(r.get("eval_type", "unknown_eval"))
    status_str = str(r.get("status", "unknown")).capitalize()
    
    created_raw = r.get("created_at")
    if created_raw:
        try:
            date_str = pd.to_datetime(created_raw).strftime("%Y-%m-%d %H:%M")
        except Exception:
            date_str = str(created_raw)[:16].replace('T', ' ')
    else:
        date_str = "no date"
    
    return f"{dataset_name} | {model} | {eval_type} | {status_str} | {date_str}"
