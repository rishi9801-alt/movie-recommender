import pandas as pd
import os

DATA_PATH = "data"

all_data = []

for file in os.listdir(DATA_PATH):
    if file.endswith(".csv"):
        path = os.path.join(DATA_PATH, file)
        df = pd.read_csv(path)

        print("Processing:", file)

        if "title" in df.columns:
            title_col = "title"
        elif "Movie_Name" in df.columns:
            title_col = "Movie_Name"
        elif "name" in df.columns:
            title_col = "name"
        else:
            continue

        text_cols = [col for col in df.columns if col != title_col]

        df[text_cols] = df[text_cols].fillna("")

        df["tags"] = df[text_cols].astype(str).agg(" ".join, axis=1)

        df = df[[title_col, "tags"]]
        df.columns = ["title", "tags"]

        if "netflix" in file.lower():
            df["platform"] = "Netflix"
        elif "hotstar" in file.lower():
            df["platform"] = "Hotstar"
        elif "amazon" in file.lower():
            df["platform"] = "Amazon"
        else:
            df["platform"] = "Bollywood"

        df["type"] = "movie"

        all_data.append(df)

final_df = pd.concat(all_data, ignore_index=True)

final_df.dropna(inplace=True)
final_df["tags"] = final_df["tags"].str.lower()

final_df.to_csv("data/final_dataset.csv", index=False)

print("DONE: final_dataset.csv created successfully")