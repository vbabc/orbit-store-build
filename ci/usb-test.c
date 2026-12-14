/* Exercise the actual USB HTTP scheduler, queue, monitor and report parser
 * against a loopback server. Stub only unrelated platform/provider services. */
#include "transfer.c"
#include <assert.h>
Orbit orbit = {.mutex=PTHREAD_MUTEX_INITIALIZER};
static int saves;
int state_save_locked(void) { return 0; }
void copy_text(char *dest, size_t cap, const char *s) {
    if (cap) { size_t n = strnlen(s, cap - 1); memmove(dest,s,n); dest[n] = 0; }
}
bool storage_matches(const Job *j) { return j != NULL && !getenv("FAIL_STORAGE"); }
StateSnapshot *state_snapshot_locked(void) { return NULL; }
int state_snapshot_save(StateSnapshot *s) { (void)s; saves++; return 0; }
bool provider_browser_source(const char *s) { (void)s; return false; }
bool source_enabled_locked(const Release *r) { return r != NULL; }
bool archive_account_apply(CURL *c) { (void)c; return false; }
bool viking_apply_download(CURL *c,const Release *r) { (void)c; (void)r; return false; }
bool debrid_transfer_url_allowed(const char *url) { (void)url; return false; }
bool link_url_allowed(const char *url) { (void)url; return false; }
bool provider_transfer_url_allowed(const char *url) { (void)url; return false; }
bool provider_content_filename(const char *data,char *out,size_t cap) { (void)data;(void)out;(void)cap;return false; }
curl_socket_t provider_open_socket(void *ctx,curlsocktype p,struct curl_sockaddr *a) {
    (void)ctx; (void)p; (void)a; return CURL_SOCKET_BAD;
}
int main(int argc, char **argv) {
    assert(argc == 6 && !strncmp(argv[1], "http://127.0.0.1:", 17));
    assert(curl_global_init(CURL_GLOBAL_DEFAULT) == CURLE_OK);
    orbit.state_fd = open(".", O_DIRECTORY | O_RDONLY);
    assert(orbit.state_fd >= 0);
    if (!strcmp(argv[5],"previous")) {
        diagnostics_begin();
        cJSON *saved = transfer_usb_reports();
        cJSON *item = cJSON_GetArrayItem(saved,0);
        assert(cJSON_IsTrue(cJSON_GetObjectItem(item,"previous")));
        assert(cJSON_GetObjectItem(item,"stalled")->valueint == 1);
        assert(!strcmp(cJSON_GetObjectItem(item,"operation")->valuestring,"sync"));
        cJSON_Delete(saved);
        close(orbit.state_fd);
        curl_global_cleanup();
        return 0;
    }
    Job *j = &orbit.jobs[0];
    strcpy(j->storage_id,"usb0");
    strcpy(j->root,"/mnt/usb0");
    strcpy(j->delivery,"torbox");
    orbit.download_connections=64;
    assert(connection_budget(j,0)==16 && connection_budget(j,58)==6);
    strcpy(j->root,"/mnt/ext1");
    assert(connection_budget(j,0)==8);
    strcpy(j->root,"/mnt/usb0");
    orbit.download_connections=(unsigned)atoi(argv[2]);
    j->transfer_connections=connection_budget(j,0);
    j->delivery[0]=0;
    j->range_count=1;
    j->total=j->release.size=atoll(argv[3]);
    j->range_received[0]=atoll(argv[4]);
    strcpy(j->etag,"\"fixture\"");
    strcpy(j->release.source,"fixture");
    copy_text(j->release.url,sizeof j->release.url,argv[1]);
    Transfer t={.job=j,.release=&j->release,.connections=j->transfer_connections,
        .fd=open("part",O_RDWR|O_CREAT,0600),.started=seconds(),.policy=DOWNLOAD_POLICY_DEFAULT};
    assert(t.fd>=0);
    t.live[0]=j->range_received[0];
    t.health.since=t.started;
    t.writer=transfer_writer_start(j,t.fd,t.started,t.error,sizeof t.error);
    assert(t.writer);
    CURLcode rc=run_usb_ranges(&t,NULL);
    int failed=transfer_writer_finish(t.writer,t.error,sizeof t.error);
    close(t.fd);
    cJSON *a=transfer_usb_reports();
    assert(cJSON_GetArraySize(a)==1);
    char *record=cJSON_PrintUnformatted(a);
    printf("%s\n",record);
    free(record);
    cJSON_Delete(a);
    if (!strcmp(argv[5],"ok")) {
        if (rc || failed) fprintf(stderr,"rc=%d failed=%d %s\n",rc,failed,t.error);
        assert(!rc && !failed && j->range_received[0]==j->total && saves>0);
        if(j->total>128LL*1024*1024) assert(saves>=2);
    } else {
        assert(failed || rc);
        assert(j->range_received[0]==atoll(argv[5]));
    }
    free(t.direct);
    close(orbit.state_fd);
    curl_global_cleanup();
    return 0;
}
