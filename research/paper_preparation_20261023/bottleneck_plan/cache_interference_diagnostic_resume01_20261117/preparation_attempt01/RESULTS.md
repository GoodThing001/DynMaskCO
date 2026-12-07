# 缓存扰动诊断结果

PREPARATION_FAILED。数值结果NOT_RUN或NOT_COMPLETE。

```
Traceback (most recent call last):
  File "D:\AA_Py\A_Anaconda\Lib\site-packages\paramiko\channel.py", line 699, in recv
    out = self.in_buffer.read(nbytes, self.timeout)
          ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "D:\AA_Py\A_Anaconda\Lib\site-packages\paramiko\buffered_pipe.py", line 164, in read
    raise PipeTimeout()
paramiko.buffered_pipe.PipeTimeout

During handling of the above exception, another exception occurred:

Traceback (most recent call last):
  File "D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\cache_interference_diagnostic_resume01_20261117\dispatch.py", line 93, in main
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
  File "D:\PyCharm_\MASKCO-Main\C-VRP_Cold-chainVehicleRoutingProblem\tools\action_calibration_t2_resume.py", line 88, in operation
    stdout=out.read().decode('utf-8','replace')
           ^^^^^^^^^^
  File "D:\AA_Py\A_Anaconda\Lib\site-packages\paramiko\file.py", line 200, in read
    new_data = self._read(self._DEFAULT_BUFSIZE)
               ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "D:\AA_Py\A_Anaconda\Lib\site-packages\paramiko\channel.py", line 1361, in _read
    return self.channel.recv(size)
           ^^^^^^^^^^^^^^^^^^^^^^^
  File "D:\AA_Py\A_Anaconda\Lib\site-packages\paramiko\channel.py", line 701, in recv
    raise socket.timeout()
TimeoutError

```

本轮总墙钟689.759/5400秒，判定PREPARATION_FAILED。
