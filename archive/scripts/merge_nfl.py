import pandas as pd
import json
import os

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
MASTER_DIR = os.path.join(DATA_DIR, "master")

# Load all datasets
combine_data = pd.read_csv(os.path.join(MASTER_DIR, "NFL_Combine_Combined.csv"))
college_stats = pd.read_csv(os.path.join(MASTER_DIR, "college_stats2 2.csv"))
yearly_stats = pd.read_csv(os.path.join(MASTER_DIR, "yearly_player_data.csv"))
accolades = pd.read_csv(os.path.join(MASTER_DIR, "NFL_Accolades_Combined.csv"))
team_schemes = pd.read_csv(os.path.join(MASTER_DIR, "NFL Team Schemes.csv"))

with open(os.path.join(MASTER_DIR, "pff_combined_2018_2022.json"), "r") as f:
    pff_data = json.load(f)
pff_df = pd.json_normalize(pff_data)

# Rename columns to match a common standard
combine_data.rename(columns={"Player": "player_name"}, inplace=True)
college_stats.rename(columns={"Player Name": "player_name"}, inplace=True)
yearly_stats.rename(columns={"player_name": "player_name"}, inplace=True)  # Already correct
accolades.rename(columns={"Player": "player_name"}, inplace=True)
pff_df.rename(columns={"name": "player_name"}, inplace=True)

# Print out column names to confirm renaming worked
print("✅ Column names after renaming:")
print("Combine Data:", combine_data.columns.tolist())
print("College Stats:", college_stats.columns.tolist())
print("Yearly Stats:", yearly_stats.columns.tolist())
print("Accolades:", accolades.columns.tolist())
print("PFF Data:", pff_df.columns.tolist())

# Now, we can safely merge using 'player_name'
merged_df = combine_data.merge(college_stats, on="player_name", how="outer") \
                        .merge(yearly_stats, on="player_name", how="outer") \
                        .merge(accolades, on="player_name", how="outer") \
                        .merge(pff_df, on="player_name", how="outer")

# Save the merged file
output_path = os.path.join(MASTER_DIR, "NFL_Final_Merged.csv")
merged_df.to_csv(output_path, index=False)

print(f"✅ Merged file saved to {output_path}")
