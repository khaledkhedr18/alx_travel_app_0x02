import os
import requests
from django.conf import settings
from rest_framework.exceptions import APIException

CHAPA_SECRET_KEY = settings.CHAPA_SECRET_KEY  # your secret key starting with CHASECK
CHAPA_VERIFY_URL = settings.CHAPA_VERIFY_URL

def verify_chapa_transaction(tx_ref: str) -> dict:
    """Executes the verify API, raises exception on network or error, returns response.json()."""
    url = CHAPA_VERIFY_URL.format(tx_ref=tx_ref)
    headers = {
        "Authorization": f"Bearer {CHAPA_SECRET_KEY}",
        "Content-Type": "application/json",
    }
    try:
        r = requests.get(url, headers=headers, timeout=10)
        r.raise_for_status()
        resp = r.json()
    except requests.RequestException as e:
        raise APIException(f"Error verifying tx_ref '{tx_ref}': {e}")
    return resp  # expect keys 'status' and inside 'data': 'tx_ref', 'amount', etc.