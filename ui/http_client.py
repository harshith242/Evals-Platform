import httpx
import streamlit as st

API = "http://localhost:8000"


def get(path: str, **kwargs) -> httpx.Response | None:
    try:
        return httpx.get(f"{API}{path}", **kwargs)
    except httpx.HTTPError as err:
        st.error(f"API request failed: {err}")
        return None


def post(path: str, **kwargs) -> httpx.Response | None:
    try:
        return httpx.post(f"{API}{path}", **kwargs)
    except httpx.HTTPError as err:
        st.error(f"API request failed: {err}")
        return None


def delete(path: str, **kwargs) -> httpx.Response | None:
    try:
        return httpx.delete(f"{API}{path}", **kwargs)
    except httpx.HTTPError as err:
        st.error(f"API request failed: {err}")
        return None
