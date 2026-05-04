from socket import *

#create socket 
clientScoket = socket(AF_INET, SOCK_DGRAM)
# create a message 
    # prepare it for transport 
msg = "Connected"
while(msg!='exit'):
    msg = input()
    encoded = msg.encode()
    # send it!
    clientScoket.sendto(encoded,('localhost',9999))
    msg , serverAddrs =clientScoket.recvfrom(2048)
    print(msg.decode())
    