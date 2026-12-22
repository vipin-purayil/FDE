from fastapi import FastAPI

# Create the FastAPI application
app = FastAPI()

# Define the first GET endpoint
@app.get("/")
def home():
    return {"message": "Welcome to FastAPI"}