"""Shared, bounded, database-backed cache of public network aggregates.
No private records, credentials, wallet identifiers or tenant state enter this table.
"""
from datetime import timezone
from .network import ENDPOINTS, CACHE_SECONDS, aggregate_metrics

MAX_HISTORY=96

def _network(network):
    if network not in ENDPOINTS:
        raise ValueError("unknown network")
    return network

def _as_utc(value):
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")

def _row(row, now, cached):
    result={**row["snapshot"],"cached":cached}
    result["recorded_at"]=_as_utc(row["recorded_at"])
    result["age_seconds"]=max(0,int((now-row["recorded_at"]).total_seconds()))
    return result

def get_snapshot(store,snapshots,network):
    """Serialize provider lookups across processes with a PostgreSQL transaction lock."""
    network=_network(network)
    from psycopg.types.json import Jsonb
    with store._connect() as db:
        db.execute("SET LOCAL lock_timeout='8s'")
        db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",("aegis-public-network:"+network,))
        now=db.execute("SELECT clock_timestamp() AS now").fetchone()["now"]
        last=db.execute("SELECT recorded_at,snapshot FROM aegis_network_samples WHERE network=%s ORDER BY recorded_at DESC LIMIT 1",(network,)).fetchone()
        if last and (now-last["recorded_at"]).total_seconds()<CACHE_SECONDS:
            return _row(last,now,True)
        result=dict(snapshots.get(network))
        # A process-local hit can occur at the cooldown boundary; don't duplicate
        # an old observation under a new timestamp or claim it was a new attempt.
        if result.pop("cached",False) and last and result.get("observed_at")==last["snapshot"].get("observed_at"):
            return _row(last,now,True)
        if result.get("provider_status")=="available":
            result.update(aggregate_metrics(result["blocks"]))
        # All provider fields originate from the fixed and bounded SnapshotService.
        recorded=db.execute("INSERT INTO aegis_network_samples(network,snapshot) VALUES(%s,%s) RETURNING recorded_at",(network,Jsonb(result))).fetchone()["recorded_at"]
        db.execute("""DELETE FROM aegis_network_samples WHERE network=%s AND recorded_at IN
                    (SELECT recorded_at FROM aegis_network_samples WHERE network=%s ORDER BY recorded_at DESC OFFSET %s)""",
                   (network,network,MAX_HISTORY))
        return _row({"snapshot":result,"recorded_at":recorded},recorded,False)

def get_history(store,network):
    """Read aggregates only; never call the provider on this path."""
    network=_network(network)
    with store._connect() as db:
        now=db.execute("SELECT clock_timestamp() AS now").fetchone()["now"]
        rows=db.execute("""SELECT recorded_at,snapshot FROM aegis_network_samples 
                           WHERE network=%s ORDER BY recorded_at DESC LIMIT %s""",
                        (network,MAX_HISTORY)).fetchall()
    history=[]
    for row in rows:
        snap=row["snapshot"]
        valid=snap.get("provider_status")=="available"
        item={"recorded_at":_as_utc(row["recorded_at"]),"observed_at":snap.get("observed_at"),
              "provider_status":snap.get("provider_status"),"age_seconds":max(0,int((now-row["recorded_at"]).total_seconds())),
              "tip_height":snap.get("tip_height") if valid else None}
        if valid:
            item.update(aggregate_metrics(snap["blocks"]))
        else:
            # Failed samples are gaps, never zero-transaction network measurements.
            item.update({key:None for key in aggregate_metrics([])})
        history.append(item)
    return {"network":network,"source":ENDPOINTS[network],"retention_limit":MAX_HISTORY,
            "history":history,"qualification":"Overlapping recent-block samples (not unique blocks over time); header timestamps are not arrival times. No consensus or network-wide availability proof."}
