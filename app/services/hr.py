from app.repositories.hr import HRRepository
from app.schemas.hr import (
    HolidaySchema,
    PaginatedHolidays,
    PaginatedPolicies,
    PolicySchema,
)


class HRService:
    def __init__(self, repository: HRRepository) -> None:
        self.repository = repository

    def list_policies(
        self,
        country_code: str,
        limit: int,
        offset: int,
    ) -> PaginatedPolicies:
        items, total = self.repository.list_policies(country_code, limit, offset)
        return PaginatedPolicies(
            items=[
                PolicySchema(
                    code=item.code,
                    title=item.title,
                    content=item.content,
                    country_code=item.country_code,
                    effective_from=item.effective_from,
                    effective_to=item.effective_to,
                    version=item.version,
                )
                for item in items
            ],
            total=total,
            limit=limit,
            offset=offset,
        )

    def list_holidays(
        self,
        country_code: str,
        limit: int,
        offset: int,
        year: int | None,
    ) -> PaginatedHolidays:
        items, total = self.repository.list_holidays(country_code, limit, offset, year)
        return PaginatedHolidays(
            items=[
                HolidaySchema(
                    country_code=item.country_code,
                    name=item.name,
                    date=item.holiday_date,
                    is_optional=item.is_optional,
                )
                for item in items
            ],
            total=total,
            limit=limit,
            offset=offset,
        )
