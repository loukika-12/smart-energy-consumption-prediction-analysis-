# Smart Energy Consumption Prediction Analysis

A full-stack machine learning application that predicts smart energy consumption trends based on historical usage data. This system utilizes a Python backend to serve predictions from a trained model to a responsive web frontend.

## 🚀 Features
* **Predictive Modeling**: Forecasts future energy loads using a serialized machine learning model.
* **NoSQL Integration**: Scalable data storage handling structured energy consumption metrics via JSON.
* **Interactive UI**: Clean frontend dashboard to input metrics and visualize predicted energy consumption.

## 📁 Project Architecture
* `backend/` - Server application directory.
  * `app.py` - Main backend server API file.
  * `train_model.py` - Python script used to train the machine learning model.
  * `dataset.csv` - The raw CSV dataset used for training.

## 🛠️ Tech Stack
* **Frontend:** HTML5, CSS3, JavaScript
* **Backend:** Python
* **Machine Learning:** Scikit-Learn, Pandas, NumPy
* **Database:** NoSQL / JSON

## ⚙️ Installation & Setup

### 1. Clone the Repository
```bash
git clone https://github.com/loukika-12/smart-energy-consumption-prediction-analysis-.git
cd "Smart Energy analysis"
```

### 2. Set Up the Backend Environment
Create a clean virtual environment and install the required dependencies:
```bash
# Windows
python -m venv venv
venv\Scripts\activate

# Mac/Linux
python3 -m venv venv
source venv/bin/activate

# Install core dependencies
pip install pandas numpy scikit-learn
```

### 3. Run the Application
1. **Start the Backend Server**:
   Navigate to your backend directory and run your main server script:
   ```bash
   cd backend
   python app.py
   ```
2. **Launch the Frontend**:
   Open `index.html` directly in your web browser, or use the VS Code **Live Server** extension to launch the dashboard locally.

## 📊 Future Enhancements
* Implementing real-time streaming data ingestion.
* Deploying the backend API to a cloud service.
* Adding deep learning time-series models (like LSTM) for higher prediction accuracy.
