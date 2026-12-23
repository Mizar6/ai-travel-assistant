"""旅行规划智能体使用的数据工具。

天气、POI、酒店、餐饮、交通距离和高德密钥都走高德 Web 服务 REST API；
节假日信息走公开节假日接口；预算计算在本地完成。所有函数都做了降级，
单个工具失败不会让整个规划流程失败。
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import httpx

from ..config import get_settings
from ..models.schemas import Budget, TripPlan

AMAP_BASE = "https://restapi.amap.com/v3"
HOLIDAY_BASE = "https://timor.tech/api/holiday"
_TIMEOUT = 20.0
_CACHE: Dict[str, Any] = {}


def _amap_key() -> str:
    return (get_settings().vite_amap_web_key or "").strip()


async def _get_json(url: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=_TIMEOUT, trust_env=False) as client:
        response = await client.get(url, params=params)
        response.raise_for_status()
        return response.json()


async def _amap_get(path: str, params: Dict[str, Any]) -> Dict[str, Any]:
    key = _amap_key()
    if not key:
        raise RuntimeError("高德 Web 服务 Key 未配置")
    payload = dict(params)
    payload["key"] = key
    data = await _get_json(f"{AMAP_BASE}{path}", payload)
    if str(data.get("status")) != "1":
        raise RuntimeError(f"高德接口返回失败: {data.get('info') or data}")
    return data


def _date_range(start_date: str, days: int) -> List[str]:
    try:
        start = datetime.strptime(start_date, "%Y-%m-%d")
    except ValueError:
        return []
    return [(start + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(max(days, 1))]


async def weather_forecast(city: str, start_date: str, days: int) -> Dict[str, Any]:
    """查询城市天气预报。高德天气预报接口覆盖未来约 4 天。"""
    try:
        data = await _amap_get(
            "/weather/weatherInfo",
            {"city": city, "extensions": "all"},
        )
        forecasts = data.get("forecasts") or []
        casts = forecasts[0].get("casts", []) if forecasts else []
        result = {
            "city": city,
            "available_dates": [item.get("date") for item in casts],
            "casts": [
                {
                    "date": item.get("date"),
                    "day_weather": item.get("dayweather"),
                    "night_weather": item.get("nightweather"),
                    "day_temp": item.get("daytemp"),
                    "night_temp": item.get("nighttemp"),
                    "wind_direction": item.get("daywind"),
                    "wind_power": item.get("daypower"),
                }
                for item in casts
            ],
        }
        requested = _date_range(start_date, days)
        result["requested_dates"] = requested
        result["note"] = (
            "高德天气预报仅提供近期数据，超出预报范围的日期请以出行前最新预报为准。"
            if any(date not in result["available_dates"] for date in requested)
            else ""
        )
        return result
    except Exception as exc:  # noqa: BLE001
        return {"city": city, "casts": [], "error": str(exc)}


async def search_poi(keywords: str, city: str, limit: int = 6) -> List[Dict[str, Any]]:
    """高德 POI 文本检索。"""
    keywords = (keywords or "景点").strip() or "景点"
    try:
        data = await _amap_get(
            "/place/text",
            {
                "keywords": keywords,
                "city": city,
                "offset": max(1, min(limit, 20)),
                "page": 1,
                "extensions": "all",
            },
        )
        pois = data.get("pois") or []
        result: List[Dict[str, Any]] = []
        for poi in pois[:limit]:
            location = poi.get("location") or ""
            result.append(
                {
                    "name": poi.get("name") or "",
                    "address": poi.get("address") or "",
                    "type": poi.get("type") or "",
                    "location": location,
                    "tel": poi.get("tel") or "",
                    "rating": poi.get("biz_ext", {}).get("rating") if isinstance(poi.get("biz_ext"), dict) else None,
                    "cost": poi.get("biz_ext", {}).get("cost") if isinstance(poi.get("biz_ext"), dict) else None,
                }
            )
        return result
    except Exception as exc:  # noqa: BLE001
        print(f"[travel_tools] POI 检索失败 {city}/{keywords}: {exc}")
        return []


async def search_attractions(city: str, preferences: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    keyword = " ".join(preferences or []) or "热门景点"
    return await search_poi(keyword, city, limit=8)


async def search_hotels(city: str, accommodation: str = "") -> List[Dict[str, Any]]:
    return await search_poi((accommodation or "酒店").strip() or "酒店", city, limit=5)


async def search_restaurants(city: str) -> List[Dict[str, Any]]:
    return await search_poi("特色美食 餐厅", city, limit=5)


async def geocode(address: str, city: str) -> Optional[Dict[str, float]]:
    try:
        data = await _amap_get(
            "/geocode/geo",
            {"address": address, "city": city},
        )
        geocodes = data.get("geocodes") or []
        if not geocodes:
            return None
        location = (geocodes[0].get("location") or "").split(",")
        if len(location) != 2:
            return None
        return {"longitude": float(location[0]), "latitude": float(location[1])}
    except Exception as exc:  # noqa: BLE001
        print(f"[travel_tools] 地理编码失败 {city}/{address}: {exc}")
        return None


async def transport_options(origin: str, destination: str, date: str = "") -> Dict[str, Any]:
    """查询出发地到目的地的交通方案。

    高德 Web 服务只能返回驾车距离/耗时和公共交通建议，不能提供实时车次。
    这里据此估算可选交通方式，并明确提示以 12306 / 航司实时信息为准。
    """
    origin = (origin or "").strip()
    destination = (destination or "").strip()
    if not origin or not destination:
        return {"available": False, "note": "缺少出发地或目的地信息"}

    origin_loc = await geocode(origin, origin)
    destination_loc = await geocode(destination, destination)
    distance_km: Optional[float] = None
    duration_minutes: Optional[float] = None
    if origin_loc and destination_loc:
        try:
            data = await _amap_get(
                "/distance",
                {
                    "origins": f"{origin_loc['longitude']},{origin_loc['latitude']}",
                    "destination": f"{destination_loc['longitude']},{destination_loc['latitude']}",
                    "type": 1,
                },
            )
            results = data.get("results") or []
            if results:
                distance_km = round(float(results[0].get("distance") or 0) / 1000, 1)
                duration_minutes = round(float(results[0].get("duration") or 0) / 60, 1)
        except Exception as exc:  # noqa: BLE001
            print(f"[travel_tools] 距离查询失败 {origin}->{destination}: {exc}")

    if distance_km is None:
        modes = ["高铁/火车", "飞机（远距离）", "自驾"]
        note = "未查询到确切距离，建议同时查询 12306 和航司信息。"
    elif distance_km <= 300:
        modes = ["高铁/城际列车", "自驾"]
        note = "距离较近，优先考虑高铁或自驾。"
    elif distance_km <= 1000:
        modes = ["高铁", "自驾"]
        note = "中距离出行，高铁通常更省心。"
    elif distance_km <= 2000:
        modes = ["高铁", "飞机"]
        note = "中远距离，高铁和飞机均可比较。"
    else:
        modes = ["飞机", "高铁（备选）"]
        note = "远距离出行，优先查询航班。"

    return {
        "available": True,
        "origin": origin,
        "destination": destination,
        "date": date,
        "distance_km": distance_km,
        "driving_duration_minutes": duration_minutes,
        "recommended_modes": modes,
        "note": f"{note} 实时车次/航班与票价请以 12306 / 航司官方渠道为准。",
    }


async def holiday_info(date: str) -> Dict[str, Any]:
    """查询指定日期是否为节假日。失败时返回空结果。"""
    if not date:
        return {}
    cache_key = f"holiday:{date}"
    if cache_key in _CACHE:
        return _CACHE[cache_key]
    try:
        data = await _get_json(f"{HOLIDAY_BASE}/info/{date}")
        result = {
            "date": date,
            "holiday": bool((data.get("holiday") or {}).get("holiday")),
            "name": (data.get("holiday") or {}).get("name") or (data.get("type") or {}).get("name") or "",
            "wage": (data.get("holiday") or {}).get("wage"),
            "rest": (data.get("holiday") or {}).get("rest"),
        }
        _CACHE[cache_key] = result
        return result
    except Exception as exc:  # noqa: BLE001
        print(f"[travel_tools] 节假日查询失败 {date}: {exc}")
        return {"date": date, "error": str(exc)}


def recalculate_budget(plan: TripPlan, travelers: int) -> TripPlan:
    """根据每日行程中的价格字段重新汇总预算，并计算人均预算。"""
    travelers = max(int(travelers or 1), 1)
    total_attractions = 0
    total_hotels = 0
    total_meals = 0
    for day in plan.days:
        for attraction in day.attractions:
            try:
                total_attractions += int(attraction.ticket_price or 0)
            except (TypeError, ValueError):
                pass
        for meal in day.meals:
            try:
                total_meals += int(meal.estimated_cost or 0)
            except (TypeError, ValueError):
                pass
        if day.hotel:
            try:
                total_hotels += int(day.hotel.estimated_cost or 0)
            except (TypeError, ValueError):
                pass

    previous = plan.budget
    total_transportation = int(previous.total_transportation) if previous else 0
    total_inter_city_transport = int(previous.total_inter_city_transport) if previous else 0
    total = total_attractions + total_hotels + total_meals + total_transportation + total_inter_city_transport
    plan.budget = Budget(
        total_attractions=total_attractions,
        total_hotels=total_hotels,
        total_meals=total_meals,
        total_transportation=total_transportation,
        total_inter_city_transport=total_inter_city_transport,
        total=total,
    )
    plan.travelers = travelers
    plan.total_budget = total
    plan.per_person_budget = round(total / travelers, 2)
    return plan


# 兼容旧调用：把工具结果压缩成一段给 LLM 的上下文文本
def render_tool_context(
    weather: Optional[Dict[str, Any]] = None,
    attractions: Optional[List[Dict[str, Any]]] = None,
    hotels: Optional[List[Dict[str, Any]]] = None,
    restaurants: Optional[List[Dict[str, Any]]] = None,
    transport: Optional[Dict[str, Any]] = None,
    holidays: Optional[List[Dict[str, Any]]] = None,
) -> str:
    payload = {
        "weather": weather or {},
        "attractions": attractions or [],
        "hotels": hotels or [],
        "restaurants": restaurants or [],
        "transport": transport or {},
        "holidays": holidays or [],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
