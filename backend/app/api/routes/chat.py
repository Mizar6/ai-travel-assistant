"""AI 行程问答路由"""

from fastapi import APIRouter, HTTPException
from ...models.schemas import ChatPlanRequest, ChatPlanResponse, TripChatRequest, TripChatResponse
from ...services.chat_service import chat_with_trip_context
from ...services.conversational_planner import handle_chat_plan

router = APIRouter(prefix="/chat", tags=["AI问答"])


@router.post(
    "/ask",
    response_model=TripChatResponse,
    summary="AI 旅行问答",
    description="通用 AI 旅行问答；传入旅行计划时，会结合行程上下文回答"
)
async def ask_about_trip(request: TripChatRequest):
    """
    AI 旅行问答

    Args:
        request: 包含用户提问、可选的旅行计划上下文和历史对话

    Returns:
        AI 回复
    """
    try:
        print(f"\n💬 收到 AI 旅行问答: {request.message[:50]}...")

        # 将 history 转换为 dict 列表
        history = [{"role": m.role, "content": m.content} for m in (request.history or [])]

        reply = await chat_with_trip_context(
            message=request.message,
            trip_plan_dict=request.trip_plan,
            history=history,
        )

        print(f"✅ AI 回复: {reply[:80]}...")

        return TripChatResponse(
            success=True,
            reply=reply,
        )

    except Exception as e:
        print(f"❌ 行程问答失败: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"AI问答服务异常: {str(e)}"
        )


@router.post(
    "/plan",
    response_model=ChatPlanResponse,
    summary="对话式行程规划",
    description="从自然语言中抽取行程需求，缺信息时追问；信息齐全后调用工具生成行程单，并支持继续微调"
)
async def chat_plan(request: ChatPlanRequest):
    try:
        result = await handle_chat_plan(
            message=request.message,
            history=request.history,
            slots=request.slots,
            current_plan=request.current_plan,
        )
        return ChatPlanResponse(**result)
    except Exception as e:
        print(f"❌ 对话式行程规划失败: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"对话式行程规划异常: {str(e)}") from e
