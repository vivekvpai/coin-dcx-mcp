import os
import asyncio
import httpx
from typing import Optional, Union, List, Dict, Any
from dotenv import load_dotenv
import sys
from pathlib import Path
import logging
from fastmcp import FastMCP

import hmac
import hashlib
import base64
import json
import time
import requests

sys.path.append(str(Path(__file__).parent))
os.chdir(Path(__file__).parent)

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- FastMCP Server Initialization ---
mcp = FastMCP("crypto-search-mcp")

COINDCX_API_BASE_URL = "https://api.coindcx.com"

SECRET_KEY = os.getenv("COINDCX_API_SECRET_KEY")
API_KEY = os.getenv("COINDCX_API_KEY")

secret_bytes = bytes(SECRET_KEY, encoding="utf-8")

timeStamp = int(round(time.time() * 1000))


async def get_crypto_balance_from_api():
    """
    Description:
        Internal function to fetch user balance from CoinDCX API.

    Input:
        {
            "timestamp": int
        }

    Output:
        Dict: A dictionary containing the user balance information.
    Example Output:
        [
            {
                "currency": "BTC",
                "balance": 1.167,
                "locked_balance": 2.1
            }
        ]
    """
    url = f"{COINDCX_API_BASE_URL}/exchange/v1/users/balances"

    body = {"timestamp": int(round(time.time() * 1000))}
    json_body = json.dumps(body, separators=(",", ":"))
    signature = hmac.new(secret_bytes, json_body.encode(), hashlib.sha256).hexdigest()

    headers = {
        "Content-Type": "application/json",
        "X-AUTH-APIKEY": API_KEY,
        "X-AUTH-SIGNATURE": signature,
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                url, data=json_body, timeout=30.0, headers=headers
            )
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as e:
        return {"error": f"API Error: {e.response.status_code} - {e.response.text}"}
    except Exception as e:
        logger.error(f"Error fetching balance: {e}")
        return {"error": str(e)}


async def fetch_crypto_data_from_api(
    symbol: Optional[str] = None,
) -> Union[Dict[str, Any], List[Dict[str, Any]]]:
    """
    Fetches cryptocurrency market details from the CoinDCX API.

    Args:
        symbol (Optional[str]): The trading pair symbol to fetch (e.g., 'BTCINR').
                               If None, fetches all available trading pairs.

    Returns:
        Union[Dict, List[Dict]]: A dictionary for a single market, a list of all markets,
                                 or an error dictionary.
    Input:
        {
            "symbol": "BTCINR"
        }
    Output:
        {
            "symbol": "BTCINR",
            "target_currency_name": "Bitcoin",
            "base_currency_name": "Indian Rupee",
            "status": "Active",
            "min_price": 100000,
            "max_price": 200000,
            "min_quantity": 0.01,
            "max_quantity": 100
        }
    """
    url = f"{COINDCX_API_BASE_URL}/exchange/v1/markets_details"

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url, timeout=30.0)
            response.raise_for_status()
            data = response.json()

            # The API returns a list directly, not an object with a "currency_pairs" key.
            # We handle this correctly here.
            if not isinstance(data, list):
                return {"error": "Unexpected API response format: expected a list."}

            all_data = data

            if symbol:
                # Find the specific market
                for market in all_data:
                    if market.get("symbol") == symbol:
                        return market
                return {"error": f"Symbol '{symbol}' not found"}
            else:
                # Return the list of all markets
                return all_data
    except httpx.HTTPStatusError as e:
        return {"error": f"API Error: {e.response.status_code} - {e.response.text}"}
    except Exception as e:
        return {"error": f"An unexpected error occurred: {str(e)}"}


async def search_crypto_from_api(query: str) -> List[Dict[str, Any]]:
    """
    Searches for cryptocurrency trading pairs by name or symbol.

    Args:
        query (str): The search query (e.g., 'Bitcoin', 'BTC').

    Returns:
        List[Dict]: A list of matching cryptocurrency trading pairs or an error list.

    Input:
        {
            "query": "Bitcoin"
        }

    Output:
        [
            {
                "symbol": "BTCINR",
                "target_currency_name": "Bitcoin",
                "base_currency_name": "Indian Rupee",
                "status": "Active",
                "min_price": 100000,
                "max_price": 200000,
                "min_quantity": 0.01,
                "max_quantity": 100
            }
        ]
    """
    # This function calls fetch_crypto_data_from_api without a symbol to get all markets
    all_data = await fetch_crypto_data_from_api()

    # Check if the result is an error
    if isinstance(all_data, dict) and "error" in all_data:
        return [all_data]  # Return a list with the error dictionary

    # Search for matching markets
    results = []
    query_lower = query.lower()

    for market in all_data:
        symbol = market.get("symbol", "").lower()
        target_name = market.get("target_currency_name", "").lower()
        base_name = market.get("base_currency_name", "").lower()

        if (
            query_lower in symbol
            or query_lower in target_name
            or query_lower in base_name
        ):
            results.append(market)

    # Return top 10 results
    return results[:10]


@mcp.tool(
    name="get_crypto_balance",
    description="Get the current account balance from CoinDCX.",
)
async def get_crypto_balance():
    """
    Get the current account balance from CoinDCX.
    Cet Crypto Balance.

    Description:
        Used to get the current account balance from CoinDCX.
        It returns a list of the current account balance for each currency.
        Returns the Details of the current account balance for each currency.

    Returns:
        str: Formatted string with balance information for each currency,
             or an error message if the request fails.

    Raises:
        HTTPError: If there's an issue with the API request
        ValueError: If the API response is in an unexpected format

    Example input :
        {}
    Example output :
        **BTC (0.5)**
        - Locked Balance: 0.1
        **ETH (2.5)**
        - Locked Balance: 0.5
    """
    balance = await get_crypto_balance_from_api()

    if isinstance(balance, dict) and "error" in balance:
        return f"Error: {balance['error']}"

    if not isinstance(balance, list):
        return "Unexpected response format from API"

    logger.info(balance)
    result_string = ""
    for currency in balance:
        result_string += (
            f"**{currency.get('currency')} ({currency.get('balance')})**\n"
            f"  - Locked Balance: {currency.get('locked_balance', 'N/A')}\n"
        )
    return result_string or "No balance information available"


@mcp.tool(
    name="get_crypto_price",
    description="Get the market details for a specific cryptocurrency trading pair.",
)
async def get_crypto_price(symbol: str) -> str:
    """
    Gets the market details for a specific cryptocurrency trading pair.

    Description:
        Used to get the market details for a specific cryptocurrency trading pair.
        It returns a string containing the cryptocurrency details or an error message.

    Args:
        symbol (str): The trading pair symbol (e.g., 'BTCINR', 'ETHINR', 'DOGEUSDT').

    Returns:
        str: A string containing the cryptocurrency details or an error message.

    Example Usage:
        get_crypto_price("BTCINR")
        get_crypto_price("ETHUSDT")

    Rules:
        - The symbol must be a valid trading pair on CoinDCX.
        - Common Indian pairs: BTCINR, ETHINR, ADAINR, DOGEINR, SHIBINR
        - Common USDT pairs: BTCUSDT, ETHUSDT, BNBUSDT, XRPUSDT

    Input:
        {
            "symbol": "BTCINR"
        }

    Output:
        {
            "symbol": "BTCINR",
            "target_currency_name": "Bitcoin",
            "base_currency_name": "Indian Rupee",
            "status": "Active",
            "min_price": 100000,
            "max_price": 200000,
            "min_quantity": 0.01,
            "max_quantity": 100
        }
    """
    if not symbol:
        return "Error: Symbol parameter is required"

    response_data = await fetch_crypto_data_from_api(symbol)

    if isinstance(response_data, dict) and "error" in response_data:
        return f"Failed to fetch cryptocurrency data: {response_data['error']}"

    # Format the response with available fields from the API
    result_string = (
        f"**{response_data.get('target_currency_name')} ({response_data.get('symbol')})**\n"
        f"  - Target Currency: {response_data.get('target_currency_short_name', 'N/A')}\n"
        f"  - Base Currency: {response_data.get('base_currency_name', 'N/A')} ({response_data.get('base_currency_short_name', 'N/A')})\n"
        f"  - Status: {response_data.get('status', 'N/A')}\n"
        f"  - Min Price: {response_data.get('min_price', 'N/A')}\n"
        f"  - Max Price: {response_data.get('max_price', 'N/A')}\n"
        f"  - Min Quantity: {response_data.get('min_quantity', 'N/A')}\n"
        f"  - Max Quantity: {response_data.get('max_quantity', 'N/A')}\n"
    )

    return result_string


@mcp.tool(
    name="get_all_crypto_prices",
    description="Get the market details for all available cryptocurrency trading pairs.",
)
async def get_all_crypto_prices() -> str:
    """
    Gets the market details for all available cryptocurrency trading pairs.

    Description:
        Used to list all the available cryptocurrency trading pairs from the CoinDCX exchange API.
        It returns a list of all the available cryptocurrency trading pairs.

    Returns:
        str: A string containing a summary of all markets or an error message.

    Example Usage:
        get_all_crypto_prices()

    Input:
        {}

    Output:
        Found 100 cryptocurrency trading pairs. Showing top 20:
        - **BTCINR**: Bitcoin / Indian Rupee
        - **ETHINR**: Ethereum / Indian Rupee
        - **DOGEINR**: Dogecoin / Indian Rupee
        - **SHIBINR**: Shiba Inu / Indian Rupee
        - **BNBINR**: Binance Coin / Indian Rupee
        - **XRPINR**: Ripple / Indian Rupee
        - **ADAINR**: Cardano / Indian Rupee
        - **SOLINR**: Solana / Indian Rupee
        - **DOTINR**: Polkadot / Indian Rupee
        - **XLMINR**: Stellar / Indian Rupee
        - **TRXINR**: Tron / Indian Rupee
        - **UNIINR**: Uniswap / Indian Rupee
        - **LTCINR**: Litecoin / Indian Rupee
        - **XRPUSDT**: Ripple / USDT
        - **ADAUSDT**: Cardano / USDT
        - **SOLUSDT**: Solana / USDT
        - **DOTUSDT**: Polkadot / USDT
        - **XLMUSDT**: Stellar / USDT
        - **TRXUSDT**: Tron / USDT
        - **UNIUSDT**: Uniswap / USDT
        - **LTCUSDT**: Litecoin / USDT
    """
    response_data = await fetch_crypto_data_from_api()

    # Correctly check if the response is an error dictionary
    if isinstance(response_data, dict) and "error" in response_data:
        return f"Failed to fetch cryptocurrency data: {response_data['error']}"

    # response_data is now guaranteed to be a list
    result_string = (
        f"Found {len(response_data)} cryptocurrency trading pairs. Showing top 20:\n\n"
    )

    # Show top 20 by max_quantity (as a proxy for market size/interest)
    sorted_by_quantity = sorted(
        response_data, key=lambda x: float(x.get("max_quantity", 0)), reverse=True
    )[:20]

    for market in sorted_by_quantity:
        result_string += (
            f"- **{market.get('symbol')}**: {market.get('target_currency_name')} / {market.get('base_currency_name')}\n"
            f"  - Price Range: {market.get('min_price', 'N/A')} - {market.get('max_price', 'N/A')}\n"
        )

    return result_string


@mcp.tool(
    name="search_crypto",
    description="Search for cryptocurrency trading pairs by name or symbol.",
)
async def search_crypto(query: str) -> str:
    """
    Searches for cryptocurrency trading pairs by name or symbol.

    Description:
        Used to search for cryptocurrency trading pairs by name or symbol.
        It returns a list of matching cryptocurrency trading pairs or an error message.
        Returns the Details of the matching or specific cryptocurrency trading pairs.

    Args:
        query (str): The search query (e.g., 'Bitcoin', 'BTC', 'Ethereum').

    Returns:
        str: A string containing matching cryptocurrency trading pairs or an error message.

    Example Usage:
        search_crypto("Bitcoin")
        search_crypto("BTC")

    Rules:
        - The query can be a cryptocurrency name or symbol.
        - The search is case-insensitive.
    """
    if not query:
        return "Error: Query parameter is required"

    results = await search_crypto_from_api(query)

    if not results or (len(results) == 1 and "error" in results[0]):
        return f"No results found for '{query}'"

    result_string = f"Found {len(results)} results for '{query}':\n\n"

    for market in results:
        result_string += (
            f"- **{market.get('symbol')}**: {market.get('target_currency_name')} / {market.get('base_currency_name')}\n"
            f"  - Price Range: {market.get('min_price', 'N/A')} - {market.get('max_price', 'N/A')}\n\n"
        )

    return result_string


@mcp.tool(
    name="get_top_cryptos",
    description="Get the top cryptocurrencies by maximum allowed trade quantity.",
)
async def get_top_cryptos(limit: Union[int, str] = 10) -> str:
    """
    Gets the top cryptocurrencies by maximum allowed trade quantity.

    Description:
        Used to get the top cryptocurrencies by maximum allowed trade quantity.
        It returns a list of the top cryptocurrencies by maximum allowed trade quantity.
        Returns the Details of the top cryptocurrencies by maximum allowed trade quantity.

    Args:
        limit (Union[int, str]): The number of top cryptocurrencies to return (default: 10).

    Returns:
        str: A string containing the top cryptocurrencies or an error message.

    Example Usage:
        get_top_cryptos()
        get_top_cryptos(5)

    Rules:
        - The limit must be a number between 1 and 50.

    Input:
        {
            "limit": 10
        }

    Output:
        Found 10 top cryptocurrencies by maximum allowed trade quantity:
        - **BTCINR**: Bitcoin / Indian Rupee
        - **ETHINR**: Ethereum / Indian Rupee
        - **DOGEINR**: Dogecoin / Indian Rupee
        - **SHIBINR**: Shiba Inu / Indian Rupee
        - **BNBINR**: Binance Coin / Indian Rupee
        - **XRPINR**: Ripple / Indian Rupee
        - **ADAINR**: Cardano / Indian Rupee
        - **SOLINR**: Solana / Indian Rupee
        - **DOTINR**: Polkadot / Indian Rupee
        - **XLMINR**: Stellar / Indian Rupee
    """
    try:
        if isinstance(limit, str):
            limit = int(limit)

        if limit < 1 or limit > 50:
            return "Error: Limit must be between 1 and 50"
    except (ValueError, TypeError):
        return "Error: Limit must be a valid number"

    response_data = await fetch_crypto_data_from_api()

    # Correctly check if the response is an error dictionary
    if isinstance(response_data, dict) and "error" in response_data:
        return f"Failed to fetch cryptocurrency data: {response_data['error']}"

    # response_data is now guaranteed to be a list
    sorted_by_quantity = sorted(
        response_data, key=lambda x: float(x.get("max_quantity", 0)), reverse=True
    )[:limit]

    result_string = (
        f"Top {len(sorted_by_quantity)} cryptocurrencies by max trade quantity:\n\n"
    )

    for i, market in enumerate(sorted_by_quantity, 1):
        result_string += (
            f"{i}. **{market.get('symbol')}**: {market.get('target_currency_name')} / {market.get('base_currency_name')}\n"
            f"   - Price Range: {market.get('min_price', 'N/A')} - {market.get('max_price', 'N/A')}\n"
        )

    return result_string


# --- Main Execution ---
if __name__ == "__main__":
    mcp.run()
