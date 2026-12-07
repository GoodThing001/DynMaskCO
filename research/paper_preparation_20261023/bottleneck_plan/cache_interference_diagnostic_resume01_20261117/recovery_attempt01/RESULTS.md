# 缓存扰动诊断结果

NOT_COMPLETE。数值结果NOT_RUN或NOT_COMPLETE。

```
Traceback (most recent call last):
  File "D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\cache_interference_diagnostic_resume01_20261117\continue_after_acceptance.py", line 71, in main
    tr.recover(conn,state)
  File "D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\tail_labelled_xtw_multigeometry_20261111\dispatch.py", line 198, in recover
    archive.extractall(destination,filter='data')
  File "D:\AA_Py\A_Anaconda\Lib\tarfile.py", line 2302, in extractall
    self._extract_one(tarinfo, path, set_attrs=not tarinfo.isdir(),
  File "D:\AA_Py\A_Anaconda\Lib\tarfile.py", line 2369, in _extract_one
    self._handle_fatal_error(e)
  File "D:\AA_Py\A_Anaconda\Lib\tarfile.py", line 2365, in _extract_one
    self._extract_member(tarinfo, os.path.join(path, tarinfo.name),
  File "D:\AA_Py\A_Anaconda\Lib\tarfile.py", line 2448, in _extract_member
    self.makefile(tarinfo, targetpath)
  File "D:\AA_Py\A_Anaconda\Lib\tarfile.py", line 2494, in makefile
    with bltn_open(targetpath, "wb") as target:
         ^^^^^^^^^^^^^^^^^^^^^^^^^^^
FileNotFoundError: [Errno 2] No such file or directory: 'D:\\PyCharm_\\MASKCO-Main\\research\\paper_preparation_20261023\\bottleneck_plan\\cache_interference_diagnostic_resume01_20261117\\run\\recovered\\outputs\\qualification_fixtures\\positive_candidate\\run\\recovered\\outputs\\cells\\CACHE_n101_22400_INJECT_CLEAR\\controller.json'

```

本轮总墙钟3153.218/5400秒，判定NOT_COMPLETE。
