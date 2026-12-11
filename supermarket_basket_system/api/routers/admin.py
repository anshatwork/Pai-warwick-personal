"""Reload the database from the CSV named in config.ini.

This drops and recreates every table, so all CRUD edits made through the API
or the CLI are lost. The route therefore needs ``?confirm=true`` and is a POST,
so a browser prefetch or a stray GET can never trigger it.
"""

from fastapi import APIRouter, Depends, HTTPException, Query

from basket_system.app import BasketApplication
from basket_system.config import AppConfig
from basket_system.data_loader import DataValidationError

from ..auth import Auditor, manager_auditor
from ..dependencies import get_config
from ..graph_cache import graph_cache
from ..schemas import ImportReport

router = APIRouter(tags=["admin"])


@router.post("/import", response_model=ImportReport)
def import_csv(confirm: bool = Query(False, description="must be true: this wipes all edits"),
               config: AppConfig = Depends(get_config),
               who: Auditor = Depends(manager_auditor)) -> ImportReport:
    if not confirm:
        raise HTTPException(400, "Import replaces all data, including edits. Repeat with ?confirm=true")
    application = BasketApplication(config)
    try:
        report = application.import_csv()
        baskets = application.repo.counts()["baskets"]
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except DataValidationError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        application.close()
        graph_cache.clear()
    who.log("IMPORT_CSV", f"rows_out={report.rows_out} baskets={baskets}")
    return ImportReport(**report.as_dict(), baskets=baskets)
