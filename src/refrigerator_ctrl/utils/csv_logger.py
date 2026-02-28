import csv
import time as t


def writeCsv(path, event, mode='a+'):
    event.insert(0, currentTime())
    try:
        with open(path, mode, newline='', encoding='utf-8') as f:
            writer = csv.writer(f, delimiter=',')
            writer.writerow(event)
            f.close()
            print(*event)
        return
    except Exception as e:
        print(currentTime(), "ERROR when writing CSV file. " + e)


def writelog(path, event, mode='a+'):
    event.insert(0, currentTime())
    try:
        with open(path, mode, newline='', encoding='utf-8') as f:
            writer = csv.writer(f, delimiter=',')
            writer.writerow(event)
            f.close()
            # print(*event)
        print(f"{event[0]}, Defrost return:{event[1]}, Operation:{event[2]}, RAG:{event[3]:{5}}, DAG:{event[4]:{5}}, Doors:{event[5]:{7}}, Frequency:{event[6]:{3}}, Error code:{event[7]:{2}}")
        return
    except Exception as e:
        print(currentTime(), "ERROR when writing CSV file. " + e)


def currentTime(ts=None):
    if ts == None:
        return t.strftime("%m-%d %H:%M", t.localtime())
    else:
        return t.strftime("%H:%M", t.localtime(ts))
