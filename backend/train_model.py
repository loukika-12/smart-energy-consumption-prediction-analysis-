import pandas as pd
import joblib
from xgboost import XGBRegressor

# Load dataset
data = pd.read_csv(
r"C:\Users\plouk\OneDrive\Documents\mini project\household_power_consumption.txt.txt",
sep=";",
low_memory=False
)

# Combine date + time
data["Datetime"] = pd.to_datetime(
    data["Date"] + " " + data["Time"],
    dayfirst=True,
    errors="coerce"
)

# Convert target column to numeric
data["Global_active_power"] = pd.to_numeric(
    data["Global_active_power"],
    errors="coerce"
)

# Drop missing values
data = data.dropna(subset=["Global_active_power", "Datetime"])

# Create time features
data["hour"] = data["Datetime"].dt.hour
data["day"] = data["Datetime"].dt.day
data["month"] = data["Datetime"].dt.month
data["weekday"] = data["Datetime"].dt.weekday

X = data[["hour", "day", "month", "weekday"]]
y = data["Global_active_power"]

# Train model
model = XGBRegressor(n_estimators=100)
model.fit(X, y)

# Save model
joblib.dump(model, "model.pkl")

print("Model trained and saved successfully!")
