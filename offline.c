// Local-only connect guard for the packaged inference service and replay checks.
#define _GNU_SOURCE
#include <errno.h>
#include <dlfcn.h>
#include <netinet/in.h>
#include <sys/socket.h>
static int local(const struct sockaddr *s){
 if(!s) return 1;
 if(s->sa_family==AF_INET) return ntohl(((const struct sockaddr_in*)s)->sin_addr.s_addr)>>24==127;
 if(s->sa_family==AF_INET6) {
  const struct in6_addr *ip=&((const struct sockaddr_in6*)s)->sin6_addr;
  return IN6_IS_ADDR_LOOPBACK(ip)||(IN6_IS_ADDR_V4MAPPED(ip)&&ip->s6_addr[12]==127);
 }
 return 1;
}
int connect(int fd,const struct sockaddr *s,socklen_t n){
 if(!local(s)){errno=ENETUNREACH;return -1;}
 return ((int(*)(int,const struct sockaddr*,socklen_t))dlsym(RTLD_NEXT,"connect"))(fd,s,n);
}
