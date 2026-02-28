import os
import time
from dataclasses import dataclass
from typing import Optional, List, Tuple

import pymongo


@dataclass
class HpcTelemetry:
    RAG: float
    DAG: float
    RAG_avg30: float
    DAG_min10: float
    leftDoor: float
    rightDoor: float
    avgDoor: float


class MongoTelemetryHpcReader:
    """
    HPC (variable-frequency) freezer telemetry reader.

    Mirrors main.py updateSensor() calculations:
      - RAG, DAG: latest sample * 0.1
      - RAG_avg30: mean of latest 7 samples * 0.1
      - DAG_min10: min of latest 10 samples * 0.1
      - door ratio: 1 - (sum / max / len) for left/right over latest 45 samples
    """

    def __init__(
        self,
        mongo_url: Optional[str] = None,
        db_name: Optional[str] = None,
        collection: Optional[str] = None,
        scale: float = 0.1,
        limit: int = 45,
    ):
        self.mongo_url = mongo_url or os.getenv("MONGO_URL", "")
        self.db_name = db_name or os.getenv("MONGO_DB_NAME", "")
        self.collection = collection or os.getenv("MONGO_COLLECTION", "")
        self.scale = scale
        self.limit = limit

        missing = [k for k, v in [
            ("MONGO_URL", self.mongo_url),
            ("MONGO_DB_NAME", self.db_name),
            ("MONGO_COLLECTION", self.collection),
        ] if not v]
        if missing:
            raise RuntimeError(
                f"Missing required environment variables: {', '.join(missing)}")

        self.client = pymongo.MongoClient(self.mongo_url)
        self.mydb = self.client[self.db_name]
        self.mycol = self.mydb[self.collection]

    def _fetch(self) -> Tuple[List[float], List[float], List[float], List[float]]:
        l_RAG, l_DAG, l_left, l_right = [], [], [], []
        query = self.mycol.find().sort('_id', -1).limit(self.limit)
        for doc in query:
            l_RAG.append(doc.get("13"))
            l_DAG.append(doc.get("14"))
            l_left.append(doc.get("15"))
            l_right.append(doc.get("16"))
        return l_RAG, l_DAG, l_left, l_right

    def read(self) -> Optional[HpcTelemetry]:
        l_RAG, l_DAG, l_left, l_right = self._fetch()

        # Guard: insufficient data
        if len(l_RAG) < 10 or len(l_DAG) < 10:
            return None

        # latest values
        RAG = round(l_RAG[0] * self.scale, 1)
        DAG = round(l_DAG[0] * self.scale, 1)

        # doors
        RAG_avg30 = round(sum(l_RAG[0:7]) / len(l_RAG[0:7]) * self.scale, 1)
        DAG_min10 = round(min(l_DAG[0:10]) * self.scale, 1)

        leftDoor = 0.0
        rightDoor = 0.0

        # door ratio
        if len(l_left) > 0 and max(l_left) != 0:
            leftDoor = round(1 - (sum(l_left) / max(l_left) / len(l_left)), 4)
        if len(l_right) > 0 and max(l_right) != 0:
            rightDoor = round(
                1 - (sum(l_right) / max(l_right) / len(l_right)), 4)

        avgDoor = round((leftDoor + rightDoor) / 2, 5)

        return HpcTelemetry(
            RAG=RAG,
            DAG=DAG,
            RAG_avg30=RAG_avg30,
            DAG_min10=DAG_min10,
            leftDoor=leftDoor,
            rightDoor=rightDoor,
            avgDoor=avgDoor,
        )
