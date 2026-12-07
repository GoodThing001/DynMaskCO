# 缓存扰动诊断结果

PREPARATION_FAILED。数值结果NOT_RUN或NOT_COMPLETE。

```
Traceback (most recent call last):
  File "D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\cache_interference_diagnostic_prepared_20261117\dispatch.py", line 88, in main
    messages=tr.execute(conn,qualification,environment=env,deadline=qdeadline)
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\tail_labelled_xtw_multigeometry_20261111\dispatch.py", line 54, in execute
    return tr.bounded(lambda: tr.remote_exec(conn, environment + PYTHON + ' -B -X utf8 -c '+shlex.quote(code)), seconds, conn.close)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "D:\PyCharm_\MASKCO-Main\C-VRP_Cold-chainVehicleRoutingProblem\tools\action_calibration_t2_resume.py", line 55, in bounded
    if not ok:raise value
              ^^^^^^^^^^^
  File "D:\PyCharm_\MASKCO-Main\C-VRP_Cold-chainVehicleRoutingProblem\tools\action_calibration_t2_resume.py", line 47, in invoke
    try:result.put((True,call()))
                         ^^^^^^
  File "D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\tail_labelled_xtw_multigeometry_20261111\dispatch.py", line 54, in <lambda>
    return tr.bounded(lambda: tr.remote_exec(conn, environment + PYTHON + ' -B -X utf8 -c '+shlex.quote(code)), seconds, conn.close)
                              ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "D:\PyCharm_\MASKCO-Main\C-VRP_Cold-chainVehicleRoutingProblem\tools\action_calibration_t2_resume.py", line 94, in remote_exec
    value=bounded(operation,150,client.close)
          ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "D:\PyCharm_\MASKCO-Main\C-VRP_Cold-chainVehicleRoutingProblem\tools\action_calibration_t2_resume.py", line 55, in bounded
    if not ok:raise value
              ^^^^^^^^^^^
  File "D:\PyCharm_\MASKCO-Main\C-VRP_Cold-chainVehicleRoutingProblem\tools\action_calibration_t2_resume.py", line 47, in invoke
    try:result.put((True,call()))
                         ^^^^^^
  File "D:\PyCharm_\MASKCO-Main\C-VRP_Cold-chainVehicleRoutingProblem\tools\action_calibration_t2_resume.py", line 91, in operation
    if code:raise RuntimeError('Remote operation failed ('+str(code)+'): '+stderr[-3000:])
            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
RuntimeError: Remote operation failed (1): Traceback (most recent call last):
  File "<string>", line 5, in <module>
AssertionError


```

本轮总墙钟575.117/5400秒，判定PREPARATION_FAILED。
