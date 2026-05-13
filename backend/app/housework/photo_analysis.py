from __future__ import annotations

from abc import ABC, abstractmethod

from sqlmodel import Session

from ..core.review_queue import create_review_item
from ..core.system_log import record_system_log
from ..models import HomePhoto, HomePhotoAnalyzeRequest, HomePhotoAssessment, HouseworkSettings, utc_now


class PhotoAnalysisProvider(ABC):
    provider_name: str

    @abstractmethod
    def analyze(
        self,
        session: Session,
        photo: HomePhoto,
        settings: HouseworkSettings,
        request: HomePhotoAnalyzeRequest | None = None,
    ) -> HomePhotoAssessment:
        """Create a local assessment record for a photo."""


class ManualPhotoAnalysisProvider(PhotoAnalysisProvider):
    provider_name = "manual"

    def analyze(
        self,
        session: Session,
        photo: HomePhoto,
        settings: HouseworkSettings,
        request: HomePhotoAnalyzeRequest | None = None,
    ) -> HomePhotoAssessment:
        summary = request.summary if request and request.summary else "Manual review ready. Add suggested jobs after reviewing the photo."
        status = "needs_review" if settings.require_review_for_photo_jobs else "completed"
        assessment = HomePhotoAssessment(
            photo_id=photo.id,
            room_id=photo.room_id,
            zone_id=photo.zone_id,
            assessment_source="manual",
            status=status,
            summary=summary,
            clutter_score=request.clutter_score if request else None,
            cleanliness_score=request.cleanliness_score if request else None,
            confidence_score=0,
        )
        photo.status = "needs_review"
        photo.updated_at = utc_now()
        session.add(photo)
        session.add(assessment)
        session.commit()
        session.refresh(assessment)
        if assessment.status == "needs_review":
            review = create_review_item(
                session,
                source_module="housework",
                source_object_type="home_photo_assessment",
                source_object_id=assessment.id,
                title="Photo review needs manual jobs",
                description=assessment.summary,
                severity="info",
                action_url="/housework/review",
            )
            assessment.review_item_id = review.id
            session.add(assessment)
            session.commit()
            session.refresh(assessment)
        return assessment


class VisionModelPhotoAnalysisProvider(PhotoAnalysisProvider):
    provider_name = "vision_model"

    def analyze(
        self,
        session: Session,
        photo: HomePhoto,
        settings: HouseworkSettings,
        request: HomePhotoAnalyzeRequest | None = None,
    ) -> HomePhotoAssessment:
        assessment = HomePhotoAssessment(
            photo_id=photo.id,
            room_id=photo.room_id,
            zone_id=photo.zone_id,
            assessment_source="vision_model",
            status="failed",
            summary="Vision analysis is disabled in this local-first build.",
            confidence_score=0,
            error_message="No external vision provider is configured. Use manual job entry or enable a provider later.",
        )
        session.add(assessment)
        session.commit()
        session.refresh(assessment)
        record_system_log(
            session,
            level="warning",
            module="housework",
            message="Photo analysis provider is unavailable",
            details={"photo_id": photo.id, "provider": self.provider_name},
        )
        review = create_review_item(
            session,
            source_module="housework",
            source_object_type="home_photo_assessment",
            source_object_id=assessment.id,
            title="Photo analysis needs manual review",
            description=assessment.error_message,
            severity="warning",
            action_url="/housework/review",
        )
        assessment.review_item_id = review.id
        session.add(assessment)
        session.commit()
        session.refresh(assessment)
        return assessment


def get_photo_analysis_provider(settings: HouseworkSettings) -> PhotoAnalysisProvider:
    if settings.analysis_enabled and settings.analysis_provider == "vision_model":
        return VisionModelPhotoAnalysisProvider()
    return ManualPhotoAnalysisProvider()
