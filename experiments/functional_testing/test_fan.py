import controller as con
import sys
import os.path
sys.path.append(
    os.path.abspath(os.path.join(os.path.dirname(__file__), os.path.pardir)))

if __name__ == '__main__':

    controller = con.sendSerial()

    print("Enter fan control mode:")
    print("0: compressor startup", "1: compressor shutdown", "3: fan speed 1",
          "4: fan speed 2", "5: fan speed 3", "6: fan speed 4", sep=os.linesep)

    while True:
        command = int(input())
        if command == 0 or command == 1 or command == 3 or command == 4 or command == 5 or command == 6:
            controller.fanValue = command
        else:
            print("Wrong input, please enter correct input.")
