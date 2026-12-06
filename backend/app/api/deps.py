"""共通依存。"""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.storage import Storage, get_storage
from app.core.tasks import TaskDispatcher, get_dispatcher

DbSession = Annotated[Session, Depends(get_session)]
StorageDep = Annotated[Storage, Depends(get_storage)]
DispatcherDep = Annotated[TaskDispatcher, Depends(get_dispatcher)]
