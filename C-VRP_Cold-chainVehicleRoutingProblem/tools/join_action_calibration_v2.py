"""Wait for the single current job's exit marker; never launch or recover work."""
import time
import action_calibration_v2_study as study


def main():
    client,_=study.transport.connect(study.ROOT/'.vscode/sftp.json')
    sf=None
    try:
        sf=study.transport.open_sftp(client)
        start=time.monotonic()
        print('Waiting for the existing v2 exit marker; no periodic automation.',flush=True)
        while time.monotonic()-start<13500:
            try:
                sf.stat(study.REMOTE+'/run.exit')
            except FileNotFoundError:
                time.sleep(60)
                continue
            print('Existing job exit marker is present.',flush=True)
            return
        raise TimeoutError('read-only join reached the original job guard duration')
    finally:
        if sf is not None:sf.close()
        client.close()


if __name__=='__main__':
    main()
