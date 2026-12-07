"""Bind the executed one-shot transport to this independent campaign."""
from pathlib import Path
HERE=Path(__file__).resolve().parent
old=HERE.parent/'xtw_n101_tail_labelled_case_20261111/attempt02/dispatch.py'
text=old.read_text(encoding='utf-8')
def change(a,b):
    global text
    if text.count(a)!=1:raise ValueError('transport binding location differs: '+a[:70])
    text=text.replace(a,b)
text=text.replace('_xtw02r','_xtwm01r').replace('maskco_xtw02r','maskco_xtwm01r')
text=text.replace('12600','25200').replace("activity.get('initial_read_upper_bound_s', 0)","activity['preclock_upper_bound_s']")
text=text.replace("activity['preparation_remaining_cap_s']","activity['preparation_cap_s']").replace("activity['qualification_remaining_cap_s']","600")
text=text.replace("activity.get('initial_read_upper_bound_s',0)","activity['preclock_upper_bound_s']")
text=text.replace('6100','18860').replace('6005','18860')
text=text.replace("AUTHORIZED_XTW_N101_TRANSFER_ATTEMPT02_ONCE","AUTHORIZED_TAIL_LABELLED_XTW_MULTIGEOMETRY_ONCE")
change("'checkpoint_catalog.json','derived_instance.json','XTW-n101.vrp','plan.json','scope.json',","'checkpoint_catalog.json','plan.json','scope.json',")
change("'protocol_lock.json','PROTOCOL.md','job.sh']","'protocol_lock.json','PROTOCOL.md','job.sh','source_selection.json'] + [e['file'] for e in plan['derived_instances'].values()]")
change("def recover(conn, state):","""def enter_recovery():
    path=HERE/'recovery_stage_start.json'
    if not path.exists():save(path,dict(started_monotonic_s=time.perf_counter(),utc=dt.datetime.now(dt.timezone.utc).isoformat()))
    return read(path)['started_monotonic_s']+1800


def recover(conn, state):""")
change("deadline = began + min(1800, remaining())","deadline = min(enter_recovery(), began + remaining())")
text=text.replace('max(1,min(300,remaining()))','max(1,min(300,remaining(),enter_recovery()-time.perf_counter()))')
# The same persistent supervisor is the only numerical launch. An observation loss
# preserves the worker and its hard deadline; observe can recover that exact job.
change("    except BaseException:\n        first_error=traceback.format_exc()", "    except BaseException:\n        first_error=traceback.format_exc()")
change("    finally:\n        if conn is not None:conn.close()", """    finally:
        if conn is not None:conn.close()
        if not (HERE/'activity_close.json').exists():
            activity=read(HERE/'activity_start.json')
            elapsed=time.perf_counter()-activity['started_monotonic_s']
            save(HERE/'activity_close.json',dict(status='NOT_COMPLETE',phase=stage,
                 first_failure=first_error,metered_activity_s=elapsed,
                 preclock_actual_s='UNKNOWN',preclock_upper_bound_s=activity['preclock_upper_bound_s'],
                 cumulative_debit_s=elapsed+activity['preclock_upper_bound_s'],
                 total_guard_s=25200,remaining_s=remaining(),closed_utc=dt.datetime.now(dt.timezone.utc).isoformat()))""")
(HERE/'dispatch.py').write_text(text,encoding='utf-8',newline='\n')
print('Bound one-shot dispatch and shared recovery/report deadline')
