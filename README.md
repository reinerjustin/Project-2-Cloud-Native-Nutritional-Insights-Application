# NutriScope – Cloud-Native Nutritional Insights Application

## 1. Project Overview

NutriScope is a cloud-native nutritional analytics application that processes dietary datasets and presents interactive nutritional insights through a web dashboard.

The application uses Microsoft Azure cloud services for data storage, processing, and hosting, while Supabase provides user authentication and account security.

Users can explore nutritional statistics, compare diet types, search recipes, examine macronutrient relationships, and view recipe clusters generated through machine learning.

## 2. Project Objectives

- Build a cloud-native nutritional analytics platform.
- Automate nutritional dataset processing.
- Store processed nutritional information in a NoSQL database.
- Provide interactive visualizations and nutritional comparisons.
- Implement secure user authentication and authorization.
- Support scalable cloud deployment using Azure services.
- Demonstrate cloud resource management and security practices.

## 3. Technology Stack

| Category | Technologies |
|---|---|
| Frontend | HTML5, CSS3, JavaScript |
| Data Visualization | Chart.js |
| Backend | Python, Azure Functions |
| Data Processing | Pandas |
| Machine Learning | K-means clustering |
| Cloud Platform | Microsoft Azure |
| Object Storage | Azure Blob Storage |
| NoSQL Database | Azure Cosmos DB |
| Authentication | Supabase Auth |
| API Security | Supabase JWT validation |
| Multi-Factor Authentication | TOTP |
| Source Control | Git and GitHub |
| CI/CD | GitHub Actions |
| Local Development | Python virtual environment, Azure Functions Core Tools |

## 4. System Architecture

The application follows a cloud-native architecture.

### Frontend Layer
The frontend is hosted through Azure Static Web Apps.

It provides:
- User registration and login.
- Google and GitHub authentication.
- Two-factor authentication.
- Nutritional analytics dashboard.
- Recipe search and filtering.
- Interactive charts and visualizations.
- Recipe clustering results.

### Backend Layer
Azure Functions provides serverless API endpoints.

The backend:
- Validates Supabase authentication tokens.
- Retrieves nutritional data from Cosmos DB.
- Provides recipe information.
- Generates recipe clustering results.
- Processes updated CSV datasets.

### Storage and Database Layer
Azure Blob Storage stores the original nutritional dataset.

Azure Cosmos DB stores processed nutritional information and dashboard data.

### Authentication Layer
Supabase Auth manages user authentication and sessions.

The backend validates JWT access tokens before providing protected API responses.

## 5. Cloud Services and Deployment

The deployed application uses the following Azure resources:

| Resource | Purpose |
|---|---|
| Azure Static Web App: `nutriscope-dashboard-2026` | Hosts the frontend |
| Azure Function App: `diet-insights-2136268859` | Hosts backend APIs |
| Azure Storage Account: `dietphase2136268859` | Supports cloud storage and deployment |
| Azure Cosmos DB: `diet-analysis-rg` resource group | Stores nutritional application data |

**Resource group:** `diet-analysis-rg`

### Production URLs

**Frontend:**
https://red-bush-0be9e840f.4.azurestaticapps.net

**Backend API:**
https://diet-insights-2136268859.azurewebsites.net

### Deployment Process

The frontend is deployed through Azure Static Web Apps and GitHub Actions.

The backend is deployed using Azure Functions Core Tools:

```bash
cd backend

func azure functionapp publish diet-insights-2136268859
```

The backend deployment uses remote build functionality.

## 6. Dataset Processing

The application uses `All_Diets.csv` as its nutritional dataset.

The dataset processing workflow:

1. Reads the nutritional dataset.
2. Processes and validates nutritional information.
3. Calculates nutritional statistics.
4. Organizes recipe information.
5. Stores processed results in Azure Cosmos DB.
6. Makes the processed information available through the API.

### Automated Dataset Processing

An Azure Blob Storage trigger monitors:

`datasets/All_Diets.csv`

When the dataset is created or updated, the Azure Function processes the changed file and updates the stored nutritional information.

## 7. Dashboard Features

### Nutritional Insights
- Nutritional statistics by diet type.
- Average macronutrient values.
- Total recipe counts.
- Highest-protein diet information.

### Recipe Explorer
- Search recipes.
- Filter by diet type.
- View protein-rich recipes.
- Navigate results using pagination.
- Select the number of recipes displayed per page.

### Data Visualizations
- Nutritional comparison charts.
- Recipe distribution charts.
- Macronutrient scatter plots.
- Macronutrient correlation heatmap.

### Recipe Clustering
The application uses K-means clustering to group recipes based on macronutrient characteristics, including protein, carbohydrates, and fat.

## 8. API Documentation

All three HTTP endpoints use GET requests and require a valid Supabase access token.

The token must be supplied through the HTTP Authorization header:

```http
Authorization: Bearer YOUR_SUPABASE_ACCESS_TOKEN
```

### 8.1 Nutritional Insights

```http
GET /api/insights
```

Returns nutritional statistics and dashboard insights.

### 8.2 Recipes

```http
GET /api/recipes?page=1&page_size=20
```

Returns recipe information with pagination.

Supported parameters:

| Parameter | Description |
|---|---|
| `page` | Requested page number |
| `page_size` | Number of recipes per page, maximum 100 |

### 8.3 Recipe Clustering

```http
GET /api/clusters
```

Returns recipe clustering results based on macronutrient characteristics.

### Authentication Responses

| HTTP Status | Meaning |
|---|---|
| 200 | Request successful |
| 400 | Invalid request parameters |
| 401 | Authentication required or token rejected |
| 503 | Authentication verification unavailable |

## 9. Authentication and Security

NutriScope implements multiple authentication and security mechanisms.

### Supabase Authentication
- Email and password registration.
- Email and password login.
- Google OAuth.
- GitHub OAuth.
- Session management.
- Logout functionality.

### Multi-Factor Authentication

The application supports TOTP-based two-factor authentication.

Users can:
- Enroll an authenticator application.
- Scan a QR code.
- Verify six-digit authentication codes.
- Disable two-factor authentication.

Backend MFA enforcement tests verify that insufficient authentication assurance is rejected when MFA is required.

### API Security

The backend:
- Validates Supabase JWT access tokens.
- Rejects unauthenticated requests.
- Checks authentication before processing protected API requests.

### Secrets Management

Sensitive configuration is maintained outside the Git repository.

The `.gitignore` file excludes:
- `.env`
- `.env.*`
- `local.settings.json`
- Python virtual environments.
- Python generated files.

The Supabase publishable key is used by the frontend. The Supabase service-role key must remain private and must never be exposed in frontend code or committed to GitHub.

### Database Security

Supabase Row Level Security policies have been reviewed in the project database.

Security policies should continue to be reviewed whenever database tables or application access requirements change.

## 10. Installation and Local Development

### Prerequisites

Install the following:

- Python 3.14.
- Node.js, if needed for additional frontend development tools.
- Azure CLI.
- Azure Functions Core Tools.
- Git.
- Access to the Azure and Supabase projects.

### Clone the Repository

```bash
git clone https://github.com/reinerjustin/Project-2-Cloud-Native-Nutritional-Insights-Application.git

cd Project-2-Cloud-Native-Nutritional-Insights-Application
```

### Create a Python Virtual Environment

```bash
python3 -m venv .venv

source .venv/bin/activate
```

### Install Backend Dependencies

```bash
cd backend

pip install -r requirements.txt
```

### Configure Environment Variables

Create a local `backend/local.settings.json` file.

Add the required configuration using your own Azure and Supabase values.

Configuration includes:

- Azure Functions runtime settings.
- Dataset Blob Storage connection configuration.
- `BLOB_ACCOUNT_URL`.
- `COSMOS_ENDPOINT`.
- `COSMOS_DATABASE`.
- `COSMOS_RECIPES_CONTAINER`.
- `COSMOS_DASHBOARD_CONTAINER`.
- `SUPABASE_URL`.
- `SUPABASE_PUBLISHABLE_KEY`.
- `SUPABASE_SERVICE_ROLE_KEY`.

Do not commit this file to GitHub.

### Start the Backend

```bash
cd backend

func start
```

### Start the Frontend

Open another terminal:

```bash
cd frontend

python -m http.server 8000
```

Open the application:

```text
http://localhost:8000
```

Local frontend development also requires a valid Supabase configuration in `frontend/config.js`.

### Run Backend Tests

From the repository root:

```bash
python -m unittest discover -s backend/tests -p "test_*.py" -v
```

## 11. Continuous Integration and Deployment

The repository contains GitHub Actions workflows.

### Frontend Workflow

The Azure Static Web Apps workflow:
- Runs when changes are pushed to `main`.
- Builds and deploys the frontend.
- Uses a GitHub repository secret for the Azure deployment token.

### Backend Workflow

The backend workflow currently performs:
- Python syntax checks.
- Docker image builds.
- Docker container execution.
- Container output verification.

The Azure Function App is published separately using Azure Functions Core Tools.

## 12. Security and Compliance Considerations

The application incorporates:

- Authenticated API access.
- JWT validation.
- Supabase authentication.
- OAuth authentication.
- TOTP multi-factor authentication.
- Database access controls.
- Environment-based secret configuration.
- GitHub-based source control.

These controls demonstrate implemented security measures. They should not be interpreted as formal certification of compliance with GDPR, HIPAA, or other regulatory frameworks.

Formal compliance requires additional assessment, documentation, operational controls, and verification.

## 13. Azure Resource Cleanup

Azure resources may continue generating costs while deployed.

Before deleting resources:

1. Open the Azure Portal.
2. Navigate to the `diet-analysis-rg` resource group.
3. Review all resources in the group.
4. Identify the Static Web App, Function App, Storage Account, Cosmos DB account, and any associated resources.
5. Confirm that no resources are shared with other applications.
6. Export or retain any required project data and screenshots.
7. Delete resources that are no longer needed.

**Important:** Deleting a resource group can permanently delete every resource contained within it. Confirm that the group is dedicated to NutriScope before deleting the entire group.

## 14. Project Repository

GitHub Repository:

https://github.com/reinerjustin/Project-2-Cloud-Native-Nutritional-Insights-Application

The `main` branch contains the merged Phase 3 implementation.

## 15. Conclusion

NutriScope demonstrates how cloud-native technologies can be used to develop a nutritional analytics platform.

By combining Azure serverless computing, cloud storage, NoSQL database services, interactive web technologies, and secure authentication, the application provides an integrated environment for processing and exploring nutritional data.

The project demonstrates practical experience with cloud deployment, backend development, data processing, visualization, authentication, API security, and cloud resource management.
