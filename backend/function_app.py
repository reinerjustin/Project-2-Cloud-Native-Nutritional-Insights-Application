import io
import hashlib
import json
import logging
import math
import os
import time
import urllib.error
import urllib.request

from datetime import datetime, timezone

import pandas as pd
import jwt
from jwt import PyJWKClient
import azure.functions as func

from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient
from azure.cosmos import CosmosClient
from azure.cosmos.exceptions import CosmosResourceNotFoundError


app = func.FunctionApp()

NUTRITION_COLUMNS = [
    "Protein(g)",
    "Carbs(g)",
    "Fat(g)"
]


def json_records(dataframe):
    """Convert a DataFrame into JSON-compatible records."""

    records = []

    for row in dataframe.to_dict(orient="records"):

        clean_row = {}

        for key, value in row.items():

            if pd.isna(value):
                clean_row[key] = None

            elif hasattr(value, "item"):
                clean_row[key] = value.item()

            else:
                clean_row[key] = value

        records.append(clean_row)

    return records


def download_dataset():
    """
    Download All_Diets.csv from real Azure Blob Storage.

    Local development:
        DefaultAzureCredential uses the Azure CLI login.

    Azure deployment:
        DefaultAzureCredential uses the Function App's
        managed identity.
    """

    account_url = os.environ["BLOB_ACCOUNT_URL"]

    container_name = os.getenv(
        "BLOB_CONTAINER_NAME",
        "datasets"
    )

    blob_name = os.getenv(
        "BLOB_NAME",
        "All_Diets.csv"
    )

    credential = DefaultAzureCredential()

    blob_service = BlobServiceClient(
        account_url=account_url,
        credential=credential
    )

    try:

        blob_client = blob_service.get_blob_client(
            container=container_name,
            blob=blob_name
        )

        logging.info(
            "Downloading dataset: %s",
            blob_name
        )

        file_bytes = (
            blob_client
            .download_blob()
            .readall()
        )

        logging.info(
            "Dataset downloaded successfully."
        )

        return file_bytes

    finally:

        blob_service.close()
        credential.close()


def process_nutritional_data(csv_bytes):
    """
    Clean the dataset and calculate dashboard insights.
    """

    df = pd.read_csv(
        io.BytesIO(csv_bytes)
    )

    required_columns = [
        "Diet_type",
        *NUTRITION_COLUMNS
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:

        raise ValueError(
            "Dataset is missing required columns: "
            + ", ".join(missing_columns)
        )

    total_recipes = len(df)

    # ----------------------------------
    # 1. Clean numerical values
    # ----------------------------------

    missing_macro_values = 0

    for column in NUTRITION_COLUMNS:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

        missing_macro_values += int(
            df[column].isna().sum()
        )

        column_mean = df[column].mean()

        if pd.isna(column_mean):
            column_mean = 0.0

        df[column] = df[column].fillna(
            column_mean
        )

    # ----------------------------------
    # 2. Clean categorical values
    # ----------------------------------

    df["Diet_type"] = (
        df["Diet_type"]
        .fillna("Unknown")
        .astype(str)
    )

    if "Recipe_name" not in df.columns:
        df["Recipe_name"] = "Unnamed recipe"

    else:
        df["Recipe_name"] = (
            df["Recipe_name"]
            .fillna("Unnamed recipe")
        )

    if "Cuisine_type" not in df.columns:
        df["Cuisine_type"] = "Unknown"

    else:
        df["Cuisine_type"] = (
            df["Cuisine_type"]
            .fillna("Unknown")
        )

    # ----------------------------------
    # 3. Calculate average macronutrients
    # ----------------------------------

    averages = (
        df.groupby("Diet_type")[NUTRITION_COLUMNS]
        .mean()
        .reset_index()
    )

    averages = averages.rename(
        columns={
            "Diet_type": "diet_type",
            "Protein(g)": "protein_g",
            "Carbs(g)": "carbs_g",
            "Fat(g)": "fat_g"
        }
    )

    # ----------------------------------
    # 4. Calculate recipe counts
    # ----------------------------------

    recipe_counts = (
        df.groupby("Diet_type")
        .size()
        .reset_index(name="recipe_count")
    )

    recipe_counts = recipe_counts.rename(
        columns={
            "Diet_type": "diet_type"
        }
    )

    # ----------------------------------
    # 5. Calculate nutritional ratios
    # ----------------------------------

    df["Protein_to_Carbs_ratio"] = (
        df["Protein(g)"]
        / df["Carbs(g)"].where(
            df["Carbs(g)"] != 0
        )
    )

    df["Carbs_to_Fat_ratio"] = (
        df["Carbs(g)"]
        / df["Fat(g)"].where(
            df["Fat(g)"] != 0
        )
    )

    # ----------------------------------
    # 6. Find top 5 protein recipes
    #    for each diet type
    # ----------------------------------

    top_recipes = (
        df.sort_values(
            ["Diet_type", "Protein(g)"],
            ascending=[True, False]
        )
        .groupby("Diet_type")
        .head(5)
    )

    top_recipes = top_recipes.rename(
        columns={
            "Diet_type": "diet_type",
            "Recipe_name": "recipe_name",
            "Cuisine_type": "cuisine_type",
            "Protein(g)": "protein_g",
            "Carbs(g)": "carbs_g",
            "Fat(g)": "fat_g",
            "Protein_to_Carbs_ratio":
                "protein_to_carbs_ratio",
            "Carbs_to_Fat_ratio":
                "carbs_to_fat_ratio"
        }
    )

    top_recipes = top_recipes[
        [
            "diet_type",
            "recipe_name",
            "cuisine_type",
            "protein_g",
            "carbs_g",
            "fat_g",
            "protein_to_carbs_ratio",
            "carbs_to_fat_ratio"
        ]
    ]

    # ----------------------------------
    # 7. Find the diet with the highest
    #    average protein content
    # ----------------------------------

    highest_protein_diet = (
        averages.sort_values(
            "protein_g",
            ascending=False
        ).iloc[0]
    )

    highest_protein_diet = {
        "diet_type": highest_protein_diet["diet_type"],
        "average_protein_g": float(
            highest_protein_diet["protein_g"]
        )
    }

    # ----------------------------------
    # 8. Find most common cuisine
    #    for each diet type
    # ----------------------------------

    common_cuisines = []

    for diet, group in df.groupby("Diet_type"):

        cuisine_counts = (
            group["Cuisine_type"]
            .value_counts()
        )

        most_common = (
            cuisine_counts.index[0]
            if not cuisine_counts.empty
            else "Unknown"
        )

        common_cuisines.append(
            {
                "diet_type": diet,
                "cuisine_type": most_common
            }
        )

    # ----------------------------------
    # Prepare all cleaned recipe records
    # ----------------------------------

    recipe_dataframe = df.rename(
        columns={
            "Diet_type": "diet_type",
            "Recipe_name": "recipe_name",
            "Cuisine_type": "cuisine_type",
            "Protein(g)": "protein_g",
            "Carbs(g)": "carbs_g",
            "Fat(g)": "fat_g",
            "Protein_to_Carbs_ratio": "protein_to_carbs_ratio",
            "Carbs_to_Fat_ratio": "carbs_to_fat_ratio"
        }
    )

    cleaned_recipes = json_records(recipe_dataframe)

    # ----------------------------------
    # 9. Calculate macronutrient correlations
    # ----------------------------------

    correlation = df[NUTRITION_COLUMNS].corr(
        method="pearson"
    )

    heatmap_labels = {
        "Protein(g)": "Protein",
        "Carbs(g)": "Carbohydrates",
        "Fat(g)": "Fat"
    }

    nutrient_correlation = {
        "labels": [
            heatmap_labels[column]
            for column in NUTRITION_COLUMNS
        ],
        "matrix": [
            [
                round(float(correlation.loc[row, column]), 4)
                for column in NUTRITION_COLUMNS
            ]
            for row in NUTRITION_COLUMNS
        ]
    }

    # ----------------------------------
    # 10. Build final API response
    # ----------------------------------

    result = {

        "metadata": {

            "dataset": "All_Diets.csv",

            "generated_at_utc":
                datetime.now(
                    timezone.utc
                ).isoformat(),

            "total_recipes": total_recipes,

            "missing_macro_values_filled":
                missing_macro_values

        },

        "diet_types": sorted(
            df["Diet_type"].unique().tolist()
        ),

        "averages_by_diet":
            json_records(averages),

        "recipe_counts_by_diet":
            json_records(recipe_counts),

        "top_protein_recipes":
            json_records(top_recipes),

        "highest_protein_diet":
            highest_protein_diet,

        "most_common_cuisine_by_diet":
            common_cuisines,

        "nutrient_correlation":
            nutrient_correlation

    }

    result["recipes"] = cleaned_recipes

    return result



# ======================================
# COSMOS DB PERSISTENCE
# ======================================

def persist_dataset_results(csv_bytes, results):
    """
    Persist cleaned recipes and dashboard summaries.

    Recipe records are written in transactional batches
    grouped by diet_type.

    The active dataset pointer is updated only after
    every recipe batch has succeeded.
    """

    dataset_version = hashlib.sha256(
        csv_bytes
    ).hexdigest()

    credential = DefaultAzureCredential()

    client = CosmosClient(
        os.environ["COSMOS_ENDPOINT"],
        credential=credential
    )

    try:
        database = client.get_database_client(
            os.environ["COSMOS_DATABASE"]
        )

        recipes_container = database.get_container_client(
            os.environ["COSMOS_RECIPES_CONTAINER"]
        )

        dashboard_container = database.get_container_client(
            os.environ["COSMOS_DASHBOARD_CONTAINER"]
        )

        # Check whether this dataset is already active.
        try:
            active_dataset = dashboard_container.read_item(
                item="active_dataset",
                partition_key="active_dataset"
            )

            if (
                active_dataset.get("dataset_version") == dataset_version
                and "nutrient_correlation" in active_dataset.get("summary", {})
            ):
                logging.info(
                    "Dataset %s is already active with the required summary. "
                    "Skipping persistence.",
                    dataset_version
                )
                return False

        except CosmosResourceNotFoundError:
            pass

        # Group recipe documents by their partition key.
        grouped_recipes = {}

        for index, recipe in enumerate(results["recipes"]):

            diet_type = str(
                recipe.get("diet_type") or "Unknown"
            )

            document = {
                **recipe,
                "id": f"{dataset_version}_{index}",
                "diet_type": diet_type,
                "dataset_version": dataset_version
            }

            grouped_recipes.setdefault(
                diet_type,
                []
            ).append(document)

        total_written = 0

        # Cosmos transactional batches support up to 100
        # operations per batch, within one partition.
        for diet_type, documents in grouped_recipes.items():

            for start in range(0, len(documents), 100):

                batch_documents = documents[
                    start:start + 100
                ]

                batch_operations = [
                    ("upsert", (document,))
                    for document in batch_documents
                ]

                # The Cosmos SDK raises CosmosBatchOperationError
                # if any operation in this transactional batch fails.
                recipes_container.execute_item_batch(
                    batch_operations=batch_operations,
                    partition_key=diet_type
                )

                total_written += len(batch_documents)

                logging.info(
                    "Persisted %s recipes for diet %s.",
                    len(batch_documents),
                    diet_type
                )

        # Keep the existing dashboard calculations,
        # but exclude the full recipe collection.
        summary = {
            key: value
            for key, value in results.items()
            if key != "recipes"
        }

        summary["metadata"]["dataset_version"] = (
            dataset_version
        )

        # Confirm that this is still the latest source CSV.
        # Event Grid events can be delayed or delivered more than once.
        current_csv_bytes = download_dataset()

        current_dataset_version = hashlib.sha256(
            current_csv_bytes
        ).hexdigest()

        if current_dataset_version != dataset_version:
            logging.warning(
                "Dataset %s is no longer the current source version. "
                "It will not become active.",
                dataset_version
            )
            return False

        # Publish the new active dataset only after all
        # recipe batches have completed successfully.
        dashboard_container.upsert_item(
            {
                "id": "active_dataset",
                "dataset_version": dataset_version,
                "total_recipes": total_written,
                "processed_at_utc": datetime.now(
                    timezone.utc
                ).isoformat(),
                "summary": summary
            }
        )

        logging.info(
            "Dataset persistence completed. Version: %s. "
            "Recipes written: %s.",
            dataset_version,
            total_written
        )

        return True

    finally:
        client.close()
        credential.close()


# ======================================
# HTTP TRIGGER
# ======================================


def authenticate_supabase_request(
    req: func.HttpRequest
) -> func.HttpResponse | None:
    """Verify Supabase JWTs and enforce MFA for users who opted in."""

    authorization = req.headers.get("Authorization", "")

    if not authorization.startswith("Bearer "):
        return func.HttpResponse(
            json.dumps({"error": "Authentication required."}),
            status_code=401,
            mimetype="application/json"
        )

    token = authorization.split(" ", 1)[1].strip()
    supabase_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    publishable_key = os.getenv("SUPABASE_PUBLISHABLE_KEY")
    service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

    if not supabase_url or not publishable_key or not service_role_key:
        logging.error("Supabase authentication settings are missing.")
        return func.HttpResponse(
            json.dumps({"error": "Authentication service is not configured."}),
            status_code=500,
            mimetype="application/json"
        )

    try:
        jwks_client = PyJWKClient(
            f"{supabase_url}/auth/v1/.well-known/jwks.json",
            cache_keys=True
        )
        signing_key = jwks_client.get_signing_key_from_jwt(token)

        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256"],
            audience="authenticated",
            issuer=f"{supabase_url}/auth/v1",
            options={"require": ["exp", "iss", "aud", "sub"]}
        )

        user_id = claims.get("sub")

        if not user_id or claims.get("role") != "authenticated":
            return func.HttpResponse(
                json.dumps({"error": "Invalid authentication token."}),
                status_code=401,
                mimetype="application/json"
            )

    except jwt.InvalidTokenError:
        return func.HttpResponse(
            json.dumps({"error": "Invalid or expired authentication token."}),
            status_code=401,
            mimetype="application/json"
        )

    except Exception:
        logging.exception("Supabase JWT verification failed.")
        return func.HttpResponse(
            json.dumps({"error": "Authentication service temporarily unavailable."}),
            status_code=503,
            mimetype="application/json"
        )

    user_request = urllib.request.Request(
        f"{supabase_url}/auth/v1/user",
        headers={
            "apikey": publishable_key,
            "Authorization": authorization,
            "Accept": "application/json"
        },
        method="GET"
    )

    try:
        with urllib.request.urlopen(user_request, timeout=10) as response:
            user = json.loads(response.read().decode("utf-8"))

        if not isinstance(user, dict) or user.get("id") != user_id:
            return func.HttpResponse(
                json.dumps({"error": "Invalid authentication token."}),
                status_code=401,
                mimetype="application/json"
            )

        factors_url = (
            f"{supabase_url}/auth/v1/admin/users/{user_id}/factors"
        )

        factors_request = urllib.request.Request(
            factors_url,
            headers={
                "apikey": service_role_key,
                "Accept": "application/json"
            },
            method="GET"
        )

        with urllib.request.urlopen(factors_request, timeout=10) as response:
            factor_data = json.loads(response.read().decode("utf-8"))

        factors = (
            factor_data.get("factors", [])
            if isinstance(factor_data, dict)
            else factor_data
        )

        if not isinstance(factors, list):
            raise ValueError("Unexpected MFA factors response.")

        has_verified_factor = any(
            isinstance(factor, dict)
            and factor.get("status") == "verified"
            for factor in factors
        )

        if has_verified_factor and claims.get("aal") != "aal2":
            return func.HttpResponse(
                json.dumps({
                    "error": "Additional authentication required.",
                    "code": "mfa_required"
                }),
                status_code=403,
                mimetype="application/json"
            )

        return None

    except urllib.error.HTTPError as error:
        if error.code in (400, 401, 403):
            return func.HttpResponse(
                json.dumps({"error": "Authentication could not be verified."}),
                status_code=401,
                mimetype="application/json"
            )

        logging.exception("Supabase authentication service returned an error.")
        return func.HttpResponse(
            json.dumps({"error": "Authentication service temporarily unavailable."}),
            status_code=503,
            mimetype="application/json"
        )

    except (urllib.error.URLError, TimeoutError):
        logging.exception("Unable to reach Supabase authentication service.")
        return func.HttpResponse(
            json.dumps({"error": "Authentication service temporarily unavailable."}),
            status_code=503,
            mimetype="application/json"
        )

    except Exception:
        logging.exception("Unexpected Supabase authentication error.")
        return func.HttpResponse(
            json.dumps({"error": "Authentication could not be verified."}),
            status_code=503,
            mimetype="application/json"
        )


@app.route(
    route="insights",
    methods=["GET"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def get_nutritional_insights(
    req: func.HttpRequest
) -> func.HttpResponse:

    auth_error = authenticate_supabase_request(req)
    if auth_error is not None:
        return auth_error

    start_time = time.perf_counter()

    credential = None
    client = None

    try:
        logging.info(
            "Nutritional insights request received."
        )

        credential = DefaultAzureCredential()

        client = CosmosClient(
            os.environ["COSMOS_ENDPOINT"],
            credential=credential
        )

        database = client.get_database_client(
            os.environ["COSMOS_DATABASE"]
        )

        dashboard_container = database.get_container_client(
            os.environ["COSMOS_DASHBOARD_CONTAINER"]
        )

        # Read the precomputed dashboard summary.
        active_dataset = dashboard_container.read_item(
            item="active_dataset",
            partition_key="active_dataset"
        )

        result = dict(active_dataset["summary"])

        execution_time = round(
            (time.perf_counter() - start_time) * 1000,
            2
        )

        result["metadata"]["execution_time_ms"] = (
            execution_time
        )

        logging.info(
            "Cached dashboard summary retrieved in %s ms.",
            execution_time
        )

        return func.HttpResponse(
            json.dumps(result, allow_nan=False),
            status_code=200,
            mimetype="application/json"
        )

    except CosmosResourceNotFoundError:
        logging.warning(
            "No active dataset found in Cosmos DB."
        )

        return func.HttpResponse(
            json.dumps({
                "error": (
                    "Dashboard data is not available yet. "
                    "Upload or process the dataset first."
                )
            }),
            status_code=503,
            mimetype="application/json"
        )

    except Exception:
        logging.exception(
            "Unable to retrieve cached nutritional insights."
        )

        return func.HttpResponse(
            json.dumps({
                "error": (
                    "Unable to retrieve nutritional insights. "
                    "Check Function App logs."
                )
            }),
            status_code=500,
            mimetype="application/json"
        )

    finally:
        if client is not None:
            client.close()

        if credential is not None:
            credential.close()


@app.route(
    route="recipes",
    methods=["GET"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def get_recipes(
    req: func.HttpRequest
) -> func.HttpResponse:

    auth_error = authenticate_supabase_request(req)
    if auth_error is not None:
        return auth_error

    credential = None
    client = None

    try:
        # Read and validate pagination parameters.
        try:
            page = int(req.params.get("page", "1"))
            page_size = int(req.params.get("page_size", "20"))
        except (TypeError, ValueError):
            return func.HttpResponse(
                json.dumps({
                    "error": "Page and page_size must be integers."
                }),
                status_code=400,
                mimetype="application/json"
            )

        if page < 1 or page_size < 1 or page_size > 100:
            return func.HttpResponse(
                json.dumps({
                    "error": (
                        "Page must be at least 1 and "
                        "page_size must be between 1 and 100."
                    )
                }),
                status_code=400,
                mimetype="application/json"
            )

        diet_type = req.params.get("diet_type")
        if diet_type:
            diet_type = diet_type.strip().lower()

        search = req.params.get("search", "").strip()

        if len(search) > 100:
            return func.HttpResponse(
                json.dumps({
                    "error": "Search text cannot exceed 100 characters."
                }),
                status_code=400,
                mimetype="application/json"
            )

        credential = DefaultAzureCredential()

        client = CosmosClient(
            os.environ["COSMOS_ENDPOINT"],
            credential=credential
        )

        database = client.get_database_client(
            os.environ["COSMOS_DATABASE"]
        )

        dashboard_container = database.get_container_client(
            os.environ["COSMOS_DASHBOARD_CONTAINER"]
        )

        recipes_container = database.get_container_client(
            os.environ["COSMOS_RECIPES_CONTAINER"]
        )

        # Identify the currently active dataset.
        active_dataset = dashboard_container.read_item(
            item="active_dataset",
            partition_key="active_dataset"
        )

        dataset_version = active_dataset["dataset_version"]

        # Build parameterized filters.
        conditions = [
            "c.dataset_version = @dataset_version"
        ]

        parameters = [
            {
                "name": "@dataset_version",
                "value": dataset_version
            }
        ]

        if diet_type:
            conditions.append("c.diet_type = @diet_type")
            parameters.append({
                "name": "@diet_type",
                "value": diet_type
            })

        if search:
            conditions.append(
                "("
                "CONTAINS(LOWER(c.recipe_name), LOWER(@search)) "
                "OR CONTAINS(LOWER(c.cuisine_type), LOWER(@search))"
                ")"
            )
            parameters.append({
                "name": "@search",
                "value": search
            })

        where_clause = " AND ".join(conditions)

        # Target a single partition when filtering by diet.
        if diet_type:
            query_options = {
                "partition_key": diet_type
            }
        else:
            query_options = {
                "enable_cross_partition_query": True
            }

        # Count matching recipes.
        count_query = (
            "SELECT VALUE COUNT(1) FROM c WHERE "
            + where_clause
        )

        count_results = list(
            recipes_container.query_items(
                query=count_query,
                parameters=parameters,
                **query_options
            )
        )

        total_count = (
            int(count_results[0])
            if count_results else 0
        )

        # Retrieve only the requested page.
        offset = (page - 1) * page_size

        page_query = (
            "SELECT * FROM c WHERE "
            + where_clause
            + " ORDER BY c.recipe_name "
            + "OFFSET @offset LIMIT @limit"
        )

        page_parameters = parameters + [
            {
                "name": "@offset",
                "value": offset
            },
            {
                "name": "@limit",
                "value": page_size
            }
        ]

        recipes = list(
            recipes_container.query_items(
                query=page_query,
                parameters=page_parameters,
                **query_options
            )
        )

        total_pages = (
            (total_count + page_size - 1) // page_size
        )

        # Remove Cosmos DB internal metadata from API results.
        clean_recipes = [
            {
                key: value
                for key, value in recipe.items()
                if not key.startswith("_")
            }
            for recipe in recipes
        ]

        response = {
            "dataset_version": dataset_version,
            "filters": {
                "diet_type": diet_type,
                "search": search
            },
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total_count": total_count,
                "total_pages": total_pages
            },
            "items": clean_recipes
        }

        return func.HttpResponse(
            json.dumps(response, allow_nan=False),
            status_code=200,
            mimetype="application/json"
        )

    except CosmosResourceNotFoundError:
        logging.warning(
            "No active dataset found for recipe search."
        )

        return func.HttpResponse(
            json.dumps({
                "error": "Recipe data is not available yet."
            }),
            status_code=503,
            mimetype="application/json"
        )

    except Exception:
        logging.exception(
            "Unable to retrieve recipes from Cosmos DB."
        )

        return func.HttpResponse(
            json.dumps({
                "error": (
                    "Unable to retrieve recipes. "
                    "Check Function App logs."
                )
            }),
            status_code=500,
            mimetype="application/json"
        )

    finally:
        if client is not None:
            client.close()

        if credential is not None:
            credential.close()



@app.route(
    route="clusters",
    methods=["GET"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def get_clusters(req: func.HttpRequest) -> func.HttpResponse:
    """Group active-dataset recipes using K-means on their macronutrients."""

    auth_error = authenticate_supabase_request(req)
    if auth_error is not None:
        return auth_error

    credential = None
    client = None

    try:
        credential = DefaultAzureCredential()
        client = CosmosClient(
            os.environ["COSMOS_ENDPOINT"],
            credential=credential
        )

        database = client.get_database_client(
            os.environ["COSMOS_DATABASE"]
        )
        dashboard_container = database.get_container_client(
            os.environ["COSMOS_DASHBOARD_CONTAINER"]
        )
        recipes_container = database.get_container_client(
            os.environ["COSMOS_RECIPES_CONTAINER"]
        )

        active_dataset = dashboard_container.read_item(
            item="active_dataset",
            partition_key="active_dataset"
        )
        dataset_version = active_dataset["dataset_version"]

        query = (
            "SELECT c.recipe_name, c.diet_type, "
            "c.protein_g, c.carbs_g, c.fat_g "
            "FROM c WHERE c.dataset_version = @dataset_version"
        )

        records = list(
            recipes_container.query_items(
                query=query,
                parameters=[{
                    "name": "@dataset_version",
                    "value": dataset_version
                }],
                enable_cross_partition_query=True
            )
        )

        # Keep only records with three finite numeric macro values.
        valid_records = []
        excluded_records = 0

        for record in records:
            try:
                values = [
                    float(record["protein_g"]),
                    float(record["carbs_g"]),
                    float(record["fat_g"])
                ]
                if not all(math.isfinite(value) for value in values):
                    raise ValueError("Non-finite macro value")
            except (KeyError, TypeError, ValueError):
                excluded_records += 1
                continue

            valid_records.append((record, values))

        if len(valid_records) < 3:
            return func.HttpResponse(
                json.dumps({
                    "error": "At least three valid recipes are required for clustering."
                }),
                status_code=422,
                mimetype="application/json"
            )

        # Standardize features so differences in macro scales
        # do not dominate the distance calculation.
        columns = list(zip(*(values for _, values in valid_records)))
        means = [sum(column) / len(column) for column in columns]
        scales = []

        for column, mean in zip(columns, means):
            variance = sum((value - mean) ** 2 for value in column) / len(column)
            standard_deviation = math.sqrt(variance)
            scales.append(standard_deviation if standard_deviation > 0 else 1.0)

        points = [
            [(value - means[index]) / scales[index]
             for index, value in enumerate(values)]
            for _, values in valid_records
        ]

        def squared_distance(left, right):
            return sum(
                (left[index] - right[index]) ** 2
                for index in range(3)
            )

        # Deterministic farthest-point initialization.
        first = min(points, key=lambda point: sum(point))
        second = max(points, key=lambda point: squared_distance(point, first))
        third = max(
            points,
            key=lambda point: min(
                squared_distance(point, first),
                squared_distance(point, second)
            )
        )
        centers = [first[:], second[:], third[:]]

        assignments = [-1] * len(points)

        # Run a bounded K-means iteration.
        for _ in range(40):
            new_assignments = [
                min(
                    range(3),
                    key=lambda cluster_id: squared_distance(
                        point, centers[cluster_id]
                    )
                )
                for point in points
            ]

            groups = [
                [
                    points[index]
                    for index, assigned in enumerate(new_assignments)
                    if assigned == cluster_id
                ]
                for cluster_id in range(3)
            ]

            new_centers = []
            for cluster_id, group in enumerate(groups):
                if not group:
                    new_centers.append(centers[cluster_id])
                    continue

                new_centers.append([
                    sum(point[feature] for point in group) / len(group)
                    for feature in range(3)
                ])

            converged = new_assignments == assignments
            assignments = new_assignments
            centers = new_centers

            if converged:
                break

        # Summarize each cluster using the original macro units.
        clusters = []

        for cluster_id in range(3):
            members = [
                valid_records[index]
                for index, assigned in enumerate(assignments)
                if assigned == cluster_id
            ]

            if members:
                average_macros = {
                    "protein_g": round(
                        sum(values[0] for _, values in members) / len(members), 2
                    ),
                    "carbs_g": round(
                        sum(values[1] for _, values in members) / len(members), 2
                    ),
                    "fat_g": round(
                        sum(values[2] for _, values in members) / len(members), 2
                    )
                }
            else:
                average_macros = {
                    "protein_g": 0,
                    "carbs_g": 0,
                    "fat_g": 0
                }

            examples = sorted(
                (
                    {
                        "recipe_name": str(record.get("recipe_name") or "Unnamed recipe"),
                        "diet_type": str(record.get("diet_type") or "Unknown")
                    }
                    for record, _ in members
                ),
                key=lambda item: item["recipe_name"].lower()
            )[:5]

            clusters.append({
                "cluster_id": cluster_id + 1,
                "recipe_count": len(members),
                "average_macros": average_macros,
                "sample_recipes": examples
            })

        response = {
            "dataset_version": dataset_version,
            "algorithm": "K-means",
            "features": ["protein_g", "carbs_g", "fat_g"],
            "cluster_count": 3,
            "total_recipes": len(valid_records),
            "excluded_records": excluded_records,
            "clusters": clusters
        }

        return func.HttpResponse(
            json.dumps(response, allow_nan=False),
            status_code=200,
            mimetype="application/json"
        )

    except CosmosResourceNotFoundError:
        logging.warning("No active dataset found for clustering.")
        return func.HttpResponse(
            json.dumps({"error": "Recipe data is not available yet."}),
            status_code=503,
            mimetype="application/json"
        )

    except Exception:
        logging.exception("Unable to generate recipe clusters.")
        return func.HttpResponse(
            json.dumps({
                "error": "Unable to generate clusters. Check Function App logs."
            }),
            status_code=500,
            mimetype="application/json"
        )

    finally:
        if client is not None:
            client.close()
        if credential is not None:
            credential.close()


@app.blob_trigger(
    arg_name="myblob",
    path="datasets/All_Diets.csv",
    connection="DATASET_STORAGE",
    source=func.BlobSource.EVENT_GRID
)
def process_dataset_on_change(myblob: func.InputStream):
    """
    Triggered whenever All_Diets.csv is created or updated.

    Reads the changed CSV and runs the existing nutritional
    data-processing function.
    """
    start_time = time.time()

    try:
        logging.info(
            "Dataset change detected: %s, size: %s bytes",
            myblob.name,
            myblob.length
        )

        # Read the updated CSV directly from the Blob Trigger.
        csv_bytes = myblob.read()

        # Reuse the existing nutritional processing function.
        results = process_nutritional_data(csv_bytes)

        # Persist recipes and publish the active dashboard dataset.
        persisted = persist_dataset_results(
            csv_bytes,
            results
        )

        logging.info(
            "Cosmos DB persistence result: %s",
            "updated" if persisted else "skipped"
        )

        execution_time = round(
            (time.time() - start_time) * 1000,
            2
        )

        logging.info(
            "Dataset processing completed successfully. "
            "Diet types: %s. Execution time: %s ms",
            len(results.get("diet_types", [])),
            execution_time
        )

    except Exception:
        logging.exception(
            "Failed to process updated nutritional dataset."
        )
        raise
