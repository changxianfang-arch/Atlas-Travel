"""POI相关API路由"""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ...services.amap_service import get_amap_service
from ...services.nearby import candidates, landmark
from ...services.unsplash_service import get_unsplash_service

router = APIRouter(prefix="/poi", tags=["POI"])


class POIDetailResponse(BaseModel):
    """POI详情响应"""

    success: bool
    message: str
    data: dict | None = None


@router.get(
    "/detail/{poi_id}",
    response_model=POIDetailResponse,
    summary="获取POI详情",
    description="根据POI ID获取详细信息,包括图片",
)
async def get_poi_detail(poi_id: str):
    """
    获取POI详情

    Args:
        poi_id: POI ID

    Returns:
        POI详情响应
    """
    try:
        amap_service = get_amap_service()

        # 调用高德地图POI详情API
        result = amap_service.get_poi_detail(poi_id)

        return POIDetailResponse(success=True, message="获取POI详情成功", data=result)

    except Exception:
        print("❌ 获取POI详情失败")
        raise HTTPException(status_code=500, detail="获取POI详情失败")


@router.get("/search", summary="搜索POI", description="根据关键词搜索POI")
async def search_poi(keywords: str, city: str = "北京"):
    """
    搜索POI

    Args:
        keywords: 搜索关键词
        city: 城市名称

    Returns:
        搜索结果
    """
    try:
        amap_service = get_amap_service()
        result = amap_service.search_poi(keywords, city)

        return {"success": True, "message": "搜索成功", "data": result}

    except Exception:
        print("❌ 搜索POI失败")
        raise HTTPException(status_code=500, detail="搜索POI失败")


@router.get("/nearby")
def nearby(
    lng: float,
    lat: float,
    kind: Literal["breakfast", "lunch", "dinner", "snack", "hotel"],
    keyword: str = "",
):
    return candidates(lng, lat, kind, keyword)


@router.get("/photo")
def get_attraction_photo(
    name: str, city: str = "", lng: float | None = None, lat: float | None = None
):
    name = name.strip()[:80]
    photo, error = None, ""
    if name and lng is not None and lat is not None:
        photo, error = landmark(lng, lat, name)
    if not photo:
        photo = get_unsplash_service().match(name, city.strip()[:40])
    return {
        "success": bool(photo),
        "data": photo,
        "message": "" if photo else error or "暂无匹配实景图",
    }
