# import socket tools
from socket import *

# create socket
serverSocket = socket(AF_INET, SOCK_DGRAM)

# specify a port to use
serverSocket.bind(('localhost',9999)) 
msg = 'empty'
# receive a message
while(msg!='exit'):
    msg, clientAddrs = serverSocket.recvfrom(2048)
    msg = msg.decode()
    #do sometihng 
    msg = msg*2
    print(msg)
    msg = input("Enter response: ")
    serverSocket.sendto(msg.encode(),clientAddrs)
    
    #Task 1: Make your server do something else
    #Task 2: Send a responce back to the client
    
    

