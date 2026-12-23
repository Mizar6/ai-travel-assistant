"""对话式旅行规划智能体。

工作流：
1. 从多轮对话中抽取行程槽位（目的地、日期、人数、预算、偏好等）。
2. 关键信息不足时主动追问。
3. 信息足够时自动调用天气、POI、酒店、餐饮、交通、节假日和预算工具。
4. 把工具结果交给 LLM 生成结构化行程单。
5. 已有行程时支持继续对话式微调（换景点、压缩预算等）。

对话记忆由前端传入的 history + slots 维护，后端不依赖进程内会话，
因此刷新页面或多实例部署也能保持上下文。
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import httpx

from ..models.schemas import (
    Attraction,
    ChatMessage,
    DayPlan,
    Hotel,
    Location,
    Meal,
    PlanAlternative,
    TransportLeg,
    TripPlan,
)
from .chat_service import _get_llm_runtime_config, chat_with_trip_context
from .travel_tools import (
    geocode,
    holiday_info,
    recalculate_budget,
    render_tool_context,
    search_attractions,
    search_hotels,
    search_poi,
    search_restaurants,
    transport_options,
    weather_forecast,
)

TODAY = datetime.now().strftime("%Y-%m-%d")

SLOT_FIELDS = [
    "origin",
    "destination",
    "start_date",
    "end_date",
    "days",
    "travelers",
    "budget",
    "preferences",
    "transportation",
    "accommodation",
    "notes",
]

DEFAULT_SLOTS: Dict[str, Any] = {
    "origin": "",
    "destination": "",
    "start_date": "",
    "end_date": "",
    "days": 0,
    "travelers": 0,
    "budget": 0,
    "preferences": [],
    "transportation": "",
    "accommodation": "",
    "notes": "",
}

SLOT_PROMPT = f"""你是一个旅行规划对话的信息抽取器。当前日期是 {TODAY}。

请根据【已有槽位】和【对话历史】理解用户本轮需求，输出一个 JSON 对象，不要输出 JSON 以外的任何文字。
字段：
- intent: new_plan / modify_plan / question / chat
- origin: 出发城市（没有则留空）
- destination: 目的地城市或地区（没有则留空）
- start_date: 出发日期 YYYY-MM-DD（没有则留空；相对日期请按当前日期换算）
- end_date: 返回日期 YYYY-MM-DD（没有则留空）
- days: 出行天数，整数（没有则填 0）
- travelers: 出行人数，整数（没有则填 0）
- budget: 预算金额（人民币，数字，没有则填 0）
- preferences: 兴趣偏好数组，例如 ["美食","自然风光"]
- transportation: 交通偏好，可留空
- accommodation: 住宿偏好，可留空
- notes: 其他补充要求
- reply: 如果缺少关键信息，用一句自然的中文追问（一次最多问一到两个最关键的缺失项）；信息齐全时填空字符串。

规则：
1. 已有槽位中的信息如果用户本轮没有修改，必须保留，不要清空。
2. 不要编造用户没有提供的信息。例如没提人数就填 0，没提预算就填 0。
3. 用户说“预算压缩 10%”“把第二天下午换成科技馆”这类话时，intent 应为 modify_plan。
4. 用户询问已生成行程中的细节时，intent 应为 question。
5. 用户只说“你好”或表达一般性问题时，intent 可以为 chat。
6. 只输出合法 JSON。"""

PLAN_PROMPT = f"""你是专业的行程规划专家。当前日期是 {TODAY}。

请根据用户需求和工具返回的真实数据，生成一份完整、可执行的旅行行程单。
只输出一个合法 JSON 对象，不要输出 Markdown 代码块、解释或前后缀。

硬性要求：
1. 景点、酒店、餐厅优先使用工具返回的真实名称和地址，不要编造具体价格、班次、开放时间或预约政策。
2. 每天安排 2-3 个景点（行程很赶时可 1-2 个），并安排早、中、晚三餐。
3. 每个景点的 location 必须是 {{"longitude": 数字, "latitude": 数字}}。
4. 所有预算字段必须是纯数字，不能是表达式。
5. 必须给出 2-3 个 alternatives 备选方案。
6. 必须给出 transport_plan，说明去程/返程的交通方式；实时班次和票价注明“以 12306 / 航司官方为准”。
7. 必须填写 origin、travelers、total_budget、per_person_budget。
8. 使用中文；天气信息没有覆盖到的日期，不要编造具体温度，可给出通用提醒。

输出 JSON 结构：
{{
  "city": "目的地",
  "cities": ["目的地"],
  "origin": "出发地",
  "start_date": "YYYY-MM-DD",
  "end_date": "YYYY-MM-DD",
  "travelers": 2,
  "total_budget": 5000,
  "per_person_budget": 2500,
  "days": [
    {{
      "date": "YYYY-MM-DD",
      "day_index": 0,
      "city": "目的地",
      "is_transfer_day": false,
      "transfer_info": "",
      "description": "当日行程概述",
      "transportation": "市内交通方式",
      "accommodation": "住宿安排",
      "hotel": {{"name":"酒店名","address":"地址","location":{{"longitude":0,"latitude":0}},"price_range":"价格范围","rating":"评分","distance":"距离","type":"类型","estimated_cost":0}},
      "attractions": [
        {{"name":"景点名","address":"地址","location":{{"longitude":0,"latitude":0}},"visit_duration":120,"description":"推荐理由","category":"类别","ticket_price":0,"reservation_required":false,"reservation_tips":""}}
      ],
      "meals": [
        {{"type":"breakfast","name":"餐厅名","address":"地址","location":{{"longitude":0,"latitude":0}},"description":"推荐理由","estimated_cost":0}}
      ]
    }}
  ],
  "weather_info": [
    {{"date":"YYYY-MM-DD","city":"目的地","day_weather":"晴","night_weather":"多云","day_temp":20,"night_temp":10,"wind_direction":"东南风","wind_power":"3级"}}
  ],
  "budget": {{"total_attractions":0,"total_hotels":0,"total_meals":0,"total_transportation":0,"total_inter_city_transport":0,"total":0}},
  "alternatives": [
    {{"title":"备选方案名","description":"方案说明","estimated_cost":0,"reason":"为什么作为备选"}}
  ],
  "transport_plan": [
    {{"from_city":"出发地","to_city":"目的地","mode":"高铁/飞机","duration":"约X小时","estimated_cost":0,"note":"以官方实时信息为准"}}
  ],
  "overall_suggestions": "总体建议"
}}"""

MODIFY_PROMPT = f"""你是行程调整专家。当前日期是 {TODAY}。

下面会给出【当前完整行程 JSON】和用户的修改要求。请你只修改用户要求影响的部分，其他内容保持不变，输出修改后的完整 JSON（结构与输入相同）。
只输出合法 JSON，不要输出解释或 Markdown 代码块。
规则：
1. 用户要求换景点、换餐厅、换酒店时，优先使用【候选 POI】中提供的真实地点。
2. 用户要求压缩预算时，减少费用较高的项目并说明变化；保留核心景点。
3. 用户要求调整某一天时，只改那一天的安排，其他天保持不变。
4. 保持所有必需字段完整，预算字段必须是数字。
5. 修改后仍要保留 alternatives、transport_plan、overall_suggestions 等字段。"""


def _normalize_slots(raw: Optional[Dict[str, Any]], previous: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    base = dict(DEFAULT_SLOTS)
    if previous:
        for key in SLOT_FIELDS:
            if previous.get(key) not in (None, "", [], 0):
                base[key] = previous[key]
    if raw:
        for key in SLOT_FIELDS:
            value = raw.get(key)
            if key == "preferences":
                if isinstance(value, list):
                    base[key] = [str(item).strip() for item in value if str(item).strip()]
            elif key in {"days", "travelers", "budget"}:
                try:
                    number = float(value or 0)
                    base[key] = int(number) if key != "budget" else (int(number) if number.is_integer() else number)
                except (TypeError, ValueError):
                    pass
            elif value not in (None, ""):
                base[key] = str(value).strip()

    # 补齐日期与天数
    start = base.get("start_date") or ""
    end = base.get("end_date") or ""
    days = int(base.get("days") or 0)
    if start and end:
        try:
            start_dt = datetime.strptime(start, "%Y-%m-%d")
            end_dt = datetime.strptime(end, "%Y-%m-%d")
            if end_dt >= start_dt:
                base["days"] = (end_dt - start_dt).days + 1
        except ValueError:
            pass
    elif start and days and not end:
        try:
            start_dt = datetime.strptime(start, "%Y-%m-%d")
            base["end_date"] = (start_dt + timedelta(days=days - 1)).strftime("%Y-%m-%d")
        except ValueError:
            pass
    elif start and end and not days:
        try:
            start_dt = datetime.strptime(start, "%Y-%m-%d")
            end_dt = datetime.strptime(end, "%Y-%m-%d")
            base["days"] = max((end_dt - start_dt).days + 1, 1)
        except ValueError:
            pass

    base["days"] = int(base.get("days") or 0)
    base["travelers"] = int(base.get("travelers") or 0)
    return base


def _missing_labels(slots: Dict[str, Any]) -> List[str]:
    missing: List[str] = []
    if not slots.get("origin"):
        missing.append("出发城市")
    if not slots.get("destination"):
        missing.append("目的地")
    if not slots.get("start_date"):
        missing.append("出发日期")
    if not (slots.get("end_date") or slots.get("days")):
        missing.append("出行天数")
    if not slots.get("travelers"):
        missing.append("出行人数")
    if not slots.get("budget"):
        missing.append("预算")
    return missing


def _build_slot_prompt(previous: Optional[Dict[str, Any]], history: List[Dict[str, str]], message: str, has_plan: bool) -> str:
    history_text = "\n".join(
        f"{item.get('role', 'user')}: {item.get('content', '')}" for item in history[-12:]
    )
    return (
        f"【已有槽位】\n{json.dumps(previous or {}, ensure_ascii=False, indent=2)}\n\n"
        f"【已有行程】\n{'有' if has_plan else '无'}\n\n"
        f"【对话历史】\n{history_text}\n\n"
        f"【用户本轮输入】\n{message}"
    )


async def _llm_json(messages: List[Dict[str, str]], max_tokens: int, temperature: float = 0.2) -> Dict[str, Any]:
    config = _get_llm_runtime_config()
    if not config["api_key"]:
        raise RuntimeError("LLM API Key 未配置")
    payload = {
        "model": config["model_id"],
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
        "response_format": {"type": "json_object"},
        "thinking": {"type": "disabled"},
    }
    url = f"{config['base_url']}/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {config['api_key']}",
    }
    async with httpx.AsyncClient(timeout=config["timeout"], trust_env=False) as client:
        response = await client.post(url, json=payload, headers=headers)
        if response.status_code == 400:
            # 某些兼容端点不支持 response_format / thinking，降级重试
            payload.pop("response_format", None)
            payload.pop("thinking", None)
            response = await client.post(url, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"].get("content") or ""
        if not content.strip():
            raise RuntimeError("LLM 返回了空内容")
        return _extract_json(content)


def _extract_json(text: str) -> Dict[str, Any]:
    text = text.strip()
    if "```json" in text:
        text = text.split("```json", 1)[1].split("```", 1)[0]
    elif "```" in text:
        text = text.split("```", 1)[1].split("```", 1)[0]
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


def _parse_location(value: Any) -> Location:
    if isinstance(value, dict):
        try:
            return Location(longitude=float(value.get("longitude") or 0), latitude=float(value.get("latitude") or 0))
        except (TypeError, ValueError):
            return Location(longitude=0, latitude=0)
    if isinstance(value, str) and "," in value:
        parts = value.split(",")
        try:
            return Location(longitude=float(parts[0]), latitude=float(parts[1]))
        except (TypeError, ValueError):
            pass
    return Location(longitude=0, latitude=0)


def _plan_required_defaults(data: Dict[str, Any], slots: Dict[str, Any]) -> Dict[str, Any]:
    city = data.get("city") or slots.get("destination") or "目的地"
    start = data.get("start_date") or slots.get("start_date") or TODAY
    days = int(slots.get("days") or 1)
    end = data.get("end_date") or slots.get("end_date") or start
    data.setdefault("city", city)
    data.setdefault("cities", [city])
    data.setdefault("origin", slots.get("origin") or "")
    data.setdefault("start_date", start)
    data.setdefault("end_date", end)
    data.setdefault("travelers", int(slots.get("travelers") or 1))
    data.setdefault("total_budget", 0)
    data.setdefault("per_person_budget", 0)
    data.setdefault("overall_suggestions", "建议提前确认景点开放时间、预约要求和交通班次。")
    data.setdefault("weather_info", [])
    data.setdefault("alternatives", [])
    data.setdefault("transport_plan", [])
    data.setdefault("budget", None)
    days_value = data.get("days")
    if not isinstance(days_value, list) or not days_value:
        # 极端情况：LLM 没有输出 days，使用工具数据无法补齐，返回一个明确错误
        raise ValueError("行程 JSON 缺少 days 数组")
    for idx, day in enumerate(days_value):
        if not isinstance(day, dict):
            raise ValueError("days 数组元素格式错误")
        day.setdefault("day_index", idx)
        day.setdefault("city", city)
        day.setdefault("is_transfer_day", False)
        day.setdefault("transfer_info", "")
        day.setdefault("description", f"第 {idx + 1} 天行程")
        day.setdefault("transportation", slots.get("transportation") or "公共交通")
        day.setdefault("accommodation", slots.get("accommodation") or "酒店")
        day.setdefault("attractions", [])
        day.setdefault("meals", [])
        if not day.get("date"):
            try:
                base = datetime.strptime(start, "%Y-%m-%d")
                day["date"] = (base + timedelta(days=idx)).strftime("%Y-%m-%d")
            except ValueError:
                day["date"] = start
    return data


def _parse_plan(text: str, slots: Dict[str, Any]) -> TripPlan:
    data = _extract_json(text)
    data = _plan_required_defaults(data, slots)
    plan = TripPlan(**data)
    plan.origin = plan.origin or slots.get("origin") or ""
    plan.travelers = max(int(plan.travelers or slots.get("travelers") or 1), 1)
    recalculate_budget(plan, plan.travelers)
    return plan


def _fallback_plan(slots: Dict[str, Any], attractions: List[Dict[str, Any]], hotels: List[Dict[str, Any]], restaurants: List[Dict[str, Any]], weather: Dict[str, Any]) -> TripPlan:
    city = slots.get("destination") or "目的地"
    start = slots.get("start_date") or TODAY
    days = int(slots.get("days") or 1)
    start_dt = datetime.strptime(start, "%Y-%m-%d")
    hotel = hotels[0] if hotels else {}
    hotel_obj = Hotel(
        name=hotel.get("name") or f"{city}推荐酒店",
        address=hotel.get("address") or "",
        location=_parse_location(hotel.get("location")),
        price_range=str(hotel.get("cost") or ""),
        rating=str(hotel.get("rating") or ""),
        distance="",
        type="酒店",
        estimated_cost=0,
    )
    day_plans: List[DayPlan] = []
    for i in range(days):
        day_attractions: List[Attraction] = []
        for j in range(2):
            item = attractions[(i * 2 + j) % len(attractions)] if attractions else {}
            day_attractions.append(
                Attraction(
                    name=item.get("name") or f"{city}景点{j + 1}",
                    address=item.get("address") or city,
                    location=_parse_location(item.get("location")),
                    visit_duration=120,
                    description="根据高德 POI 数据推荐",
                    category=item.get("type") or "景点",
                    ticket_price=0,
                )
            )
        meals: List[Meal] = []
        for meal_index, meal_type in enumerate(["breakfast", "lunch", "dinner"]):
            item = restaurants[(i * 3 + meal_index) % len(restaurants)] if restaurants else {}
            meals.append(
                Meal(
                    type=meal_type,
                    name=item.get("name") or f"{city}特色餐厅",
                    address=item.get("address") or "",
                    location=_parse_location(item.get("location")),
                    description="根据高德 POI 数据推荐",
                    estimated_cost=0,
                )
            )
        day_plans.append(
            DayPlan(
                date=(start_dt + timedelta(days=i)).strftime("%Y-%m-%d"),
                day_index=i,
                city=city,
                description=f"第 {i + 1} 天：{city}经典景点与美食",
                transportation=slots.get("transportation") or "公共交通",
                accommodation=slots.get("accommodation") or "舒适型酒店",
                hotel=hotel_obj,
                attractions=day_attractions,
                meals=meals,
            )
        )
    casts = weather.get("casts") or []
    from ..models.schemas import WeatherInfo

    weather_info = [
        WeatherInfo(
            date=item.get("date") or "",
            city=city,
            day_weather=item.get("day_weather") or "",
            night_weather=item.get("night_weather") or "",
            day_temp=item.get("day_temp") or 0,
            night_temp=item.get("night_temp") or 0,
            wind_direction=item.get("wind_direction") or "",
            wind_power=item.get("wind_power") or "",
        )
        for item in casts
    ]
    plan = TripPlan(
        city=city,
        cities=[city],
        origin=slots.get("origin") or "",
        start_date=start,
        end_date=(start_dt + timedelta(days=days - 1)).strftime("%Y-%m-%d"),
        travelers=max(int(slots.get("travelers") or 1), 1),
        days=day_plans,
        weather_info=weather_info,
        overall_suggestions="工具数据已返回，但模型整理行程单失败，以上为自动生成的基础行程，建议继续对话微调。",
        alternatives=[
            PlanAlternative(
                title="轻松版备选",
                description="减少景点数量，增加休息和自由活动时间。",
                estimated_cost=0,
                reason="适合带老人小孩或不想太赶的行程。",
            )
        ],
        transport_plan=[
            TransportLeg(
                from_city=slots.get("origin") or "",
                to_city=city,
                mode="高铁/飞机",
                duration="",
                estimated_cost=0,
                note="实时班次与票价以 12306 / 航司官方为准。",
            )
        ],
    )
    recalculate_budget(plan, plan.travelers)
    return plan


async def extract_slots(
    message: str,
    history: Optional[List[ChatMessage]] = None,
    previous_plan: Optional[Dict[str, Any]] = None,
    previous_slots: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], str, str]:
    history_dicts = [{"role": item.role, "content": item.content} for item in (history or [])]
    content = _build_slot_prompt(previous_slots, history_dicts, message, bool(previous_plan))
    raw = await _llm_json(
        [
            {"role": "system", "content": SLOT_PROMPT},
            {"role": "user", "content": content},
        ],
        max_tokens=1600,
        temperature=0.2,
    )
    intent = str(raw.get("intent") or "new_plan").strip()
    reply = str(raw.get("reply") or "").strip()
    slots = _normalize_slots(raw, previous_slots)
    return slots, intent, reply


async def generate_plan(slots: Dict[str, Any]) -> TripPlan:
    city = slots.get("destination") or ""
    start_date = slots.get("start_date") or TODAY
    days = int(slots.get("days") or 1)
    origin = slots.get("origin") or ""
    preferences = slots.get("preferences") or []
    accommodation = slots.get("accommodation") or "舒适型酒店"

    weather, attractions, hotels, restaurants, transport = await _gather_tools(
        city, origin, start_date, days, preferences, accommodation
    )
    holidays = await _gather_holidays(start_date, days)

    tool_context = render_tool_context(weather, attractions, hotels, restaurants, transport, holidays)
    user_prompt = (
        f"【用户已确认的行程需求】\n"
        f"出发地：{origin}\n目的地：{city}\n出发日期：{start_date}\n天数：{days}\n"
        f"出行人数：{slots.get('travelers')}\n预算：{slots.get('budget')} 元\n"
        f"兴趣偏好：{', '.join(preferences) if preferences else '无特别偏好'}\n"
        f"交通偏好：{slots.get('transportation') or '无特别偏好'}\n"
        f"住宿偏好：{slots.get('accommodation') or '无特别偏好'}\n"
        f"补充要求：{slots.get('notes') or '无'}\n\n"
        f"【工具返回的真实数据】\n{tool_context}"
    )
    try:
        raw = await _llm_json(
            [
                {"role": "system", "content": PLAN_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=7000,
            temperature=0.4,
        )
        plan = _parse_plan(json.dumps(raw, ensure_ascii=False), slots)
    except Exception as exc:  # noqa: BLE001
        print(f"[conversational_planner] 主规划失败，使用工具数据降级: {exc}")
        plan = _fallback_plan(slots, attractions, hotels, restaurants, weather)
    plan = recalculate_budget(plan, max(int(slots.get("travelers") or 1), 1))
    plan.origin = plan.origin or origin
    if not plan.cities:
        plan.cities = [city]
    for day in plan.days:
        if not day.city:
            day.city = city
    return plan


async def _gather_tools(
    city: str,
    origin: str,
    start_date: str,
    days: int,
    preferences: List[str],
    accommodation: str,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    import asyncio

    weather_task = weather_forecast(city, start_date, days)
    attraction_task = search_attractions(city, preferences)
    hotel_task = search_hotels(city, accommodation)
    restaurant_task = search_restaurants(city)
    transport_task = transport_options(origin, city, start_date)
    weather, attractions, hotels, restaurants, transport = await asyncio.gather(
        weather_task, attraction_task, hotel_task, restaurant_task, transport_task
    )
    return weather, attractions, hotels, restaurants, transport


async def _gather_holidays(start_date: str, days: int) -> List[Dict[str, Any]]:
    import asyncio

    try:
        end_date = (datetime.strptime(start_date, "%Y-%m-%d") + timedelta(days=max(days - 1, 0))).strftime("%Y-%m-%d")
    except ValueError:
        end_date = start_date
    results = await asyncio.gather(holiday_info(start_date), holiday_info(end_date))
    return [item for item in results if item]


def _extract_budget_cut(message: str) -> int:
    """从“预算压缩 10%”这类表达中提取压缩比例。"""
    patterns = [
        r"(?:压缩|减少|降低|削减|砍|省)[^0-9]{0,6}(\d{1,2})\s*%",
        r"预算[^0-9]{0,6}(\d{1,2})\s*%",
    ]
    for pattern in patterns:
        match = re.search(pattern, message)
        if match:
            try:
                value = int(match.group(1))
                if 1 <= value <= 90:
                    return value
            except ValueError:
                pass
    return 0


def _scale_plan_cost(plan: TripPlan, factor: float) -> TripPlan:
    """按比例调整住宿、餐饮、门票和交通费用估算。"""
    factor = max(0.1, min(factor, 1.0))
    for day in plan.days:
        if day.hotel:
            day.hotel.estimated_cost = round(float(day.hotel.estimated_cost or 0) * factor)
        for meal in day.meals:
            meal.estimated_cost = round(float(meal.estimated_cost or 0) * factor)
        for attraction in day.attractions:
            attraction.ticket_price = round(float(attraction.ticket_price or 0) * factor)
    if plan.budget:
        plan.budget.total_transportation = round(float(plan.budget.total_transportation or 0) * factor)
        plan.budget.total_inter_city_transport = round(
            float(plan.budget.total_inter_city_transport or 0) * factor
        )
    for leg in plan.transport_plan:
        leg.estimated_cost = round(float(leg.estimated_cost or 0) * factor)
    for alternative in plan.alternatives:
        alternative.estimated_cost = round(float(alternative.estimated_cost or 0) * factor)
    return recalculate_budget(plan, plan.travelers)


def _extract_modify_keyword(message: str) -> str:
    match = re.search(r"(?:换成|改为|改成|换到|换为|去|增加|添加|加上)([^，。,.!?！？\s]{2,20})", message)
    if match:
        return match.group(1).strip()
    return ""


async def modify_plan(current_plan: Dict[str, Any], message: str, slots: Dict[str, Any]) -> TripPlan:
    city = current_plan.get("city") or slots.get("destination") or ""
    keyword = _extract_modify_keyword(message)
    candidates = await search_poi(keyword, city, limit=5) if keyword else []
    user_prompt = (
        f"【当前完整行程 JSON】\n{json.dumps(current_plan, ensure_ascii=False, indent=2)}\n\n"
        f"【用户修改要求】\n{message}\n\n"
        f"【候选 POI】\n{json.dumps(candidates, ensure_ascii=False, indent=2)}"
    )
    raw = await _llm_json(
        [
            {"role": "system", "content": MODIFY_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        max_tokens=7000,
        temperature=0.3,
    )
    plan = _parse_plan(json.dumps(raw, ensure_ascii=False), slots)
    plan.travelers = max(int(plan.travelers or slots.get("travelers") or 1), 1)
    recalculate_budget(plan, plan.travelers)
    cut_percent = _extract_budget_cut(message)
    if cut_percent:
        current_total = float(
            current_plan.get("total_budget")
            or (current_plan.get("budget") or {}).get("total")
            or 0
        )
        if current_total > 0:
            target = current_total * (1 - cut_percent / 100)
            if plan.total_budget > target > 0:
                plan = _scale_plan_cost(plan, target / plan.total_budget)
            plan.overall_suggestions = (
                (plan.overall_suggestions or "").rstrip()
                + f" 费用估算已按预算压缩 {cut_percent}% 的目标调整，实际价格以预订时为准。"
            )
    return plan


async def handle_chat_plan(
    message: str,
    history: Optional[List[ChatMessage]] = None,
    slots: Optional[Dict[str, Any]] = None,
    current_plan: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """对话式行程规划入口，返回 ChatPlanResponse 所需的 dict。"""
    history = history or []
    previous_slots = slots or {}
    extracted, intent, reply = await extract_slots(message, history, current_plan, previous_slots)

    if current_plan and intent == "modify_plan":
        try:
            plan = await modify_plan(current_plan, message, extracted)
            return {
                "success": True,
                "reply": reply or "已按你的要求调整行程，更新后的行程单如下。",
                "plan": plan.model_dump(),
                "slots": extracted,
                "needs_more_info": False,
            }
        except Exception as exc:  # noqa: BLE001
            print(f"[conversational_planner] 修改行程失败: {exc}")
            return {
                "success": False,
                "reply": f"调整行程时出现了一点问题：{exc}。可以换个说法再试一次。",
                "plan": current_plan,
                "slots": extracted,
                "needs_more_info": False,
            }

    if current_plan and intent in {"question", "chat"}:
        answer = await chat_with_trip_context(message, current_plan, [{"role": item.role, "content": item.content} for item in history])
        return {
            "success": True,
            "reply": answer,
            "plan": current_plan,
            "slots": extracted,
            "needs_more_info": False,
        }

    missing = _missing_labels(extracted)
    if missing:
        fallback_reply = f"为了帮你规划行程，还需要确认：{'、'.join(missing)}。"
        return {
            "success": True,
            "reply": reply or fallback_reply,
            "plan": None,
            "slots": extracted,
            "needs_more_info": True,
        }

    # 信息齐全，自动调用工具并生成行程
    try:
        plan = await generate_plan(extracted)
        travel_days = int(extracted.get("days") or len(plan.days))
        return {
            "success": True,
            "reply": reply or f"已经为你生成{extracted.get('destination')} {travel_days} 天的行程单，可以继续对我说“把第二天下午换成科技馆”或“预算压缩 10%”来微调。",
            "plan": plan.model_dump(),
            "slots": extracted,
            "needs_more_info": False,
        }
    except Exception as exc:  # noqa: BLE001
        print(f"[conversational_planner] 生成行程失败: {exc}")
        return {
            "success": False,
            "reply": f"生成行程单时出现了问题：{exc}。请稍后再试，或者补充一下需求。",
            "plan": None,
            "slots": extracted,
            "needs_more_info": False,
        }
