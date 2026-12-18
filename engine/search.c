// EdgePuzzle: independent, bounded large-neighbourhood searches.
// Encoding: base*4 + counter-clockwise rotation. 23 means unconstrained.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define KEYS (24*24*24*24)
#define N 256
#define ANY (KEYS-1)
static uint32_t rng;
static inline uint32_t random32(void) {
    rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5;
    return rng;
}
static const int stride[4]={1,24,576,13824}, step[4]={-16,1,16,-1};
static int delta[1024][4], offsets[KEYS+1], bucket[1024*16];
static int board[N], best[N], source[N], count[N], capacity[N], key[N], fixed[N];
static int order[N], n, change[N][4], neighbours[N][4], degree[N];
static long long nodes, limit;
static int stream;
static int bound, record, accepted, walking, current;

static void index_tiles(FILE *file) {
    int tile[4], keys[1024*16], owner[1024*16], size=0;
    for(int p=0;p<N;p++){
        if(fscanf(file," %d,%d,%d,%d",tile,tile+1,tile+2,tile+3)!=4) exit(3);
        for(int r=0;r<4;r++){
            int id=4*p+r;
            for(int d=0;d<4;d++){
                int c=tile[(r+d)%4];
                if(c< -1||c==0||c>22)exit(3);
                delta[id][d]=((c==-1?0:c)-23)*stride[(d+2)%4];
            }
            // Only non-border edges may face an unfilled neighbour.
            for(int mask=0;mask<16;mask++){
                int k=ANY,valid=1;
                for(int d=0;d<4;d++){
                    int c=tile[(r+d)%4];
                    if(mask>>d&1)k+=((c==-1?0:c)-23)*stride[d];
                    else if(c==-1)valid=0;
                }
                if(valid){owner[size]=id;keys[size++]=k;offsets[k+1]++;}
            }
        }
    }
    for(int k=1;k<=KEYS;k++)offsets[k]+=offsets[k-1];
    static int cursor[KEYS];
    memcpy(cursor,offsets,sizeof(cursor));
    for(int j=0;j<size;j++)bucket[cursor[keys[j]]++]=owner[j];
}

static void search(int depth,int cost,int changed){
    if(nodes>=limit||cost>bound)return;
    nodes++;
    if(depth==n){
        if(!changed)return;
        if(cost<record){
            record=cost;memcpy(best,board,sizeof best);bound=cost-1;
            if(stream){
                printf("BEST %d",cost);
                for(int i=0;i<N;i++)printf(" %d",best[i]);
                puts("");fflush(stdout);
            }
        }
        if(cost<=current || walking){
            memcpy(source,board,sizeof source);
            current=cost;
            accepted=1;
        }
        return;
    }
    int cell=order[depth], k=key[cell], a=offsets[k], len=offsets[k+1]-a;
    if(!len)return;
    int start=len==1?0:random32()%len;
    // Canonical A before B: the second occurrence alone costs one.
    for(int extra=0;extra<=1 && cost+extra<=bound;extra++){
        for(int j=0,i=start;j<len;j++,i++){
            if(i==len)i=0;
            int id=bucket[a+i],p=id>>2;
            if(count[p]!=extra||extra==capacity[p])continue;
            board[cell]=id;count[p]++;
            int ok=1;
            for(int t=0;t<degree[cell];t++){
                int v=neighbours[cell][t];
                int next=(key[v]+=delta[id][change[cell][t]]);
                int start=offsets[next],end=offsets[next+1];
                if(start==end)ok=0;
                else if(end==start+1){
                    int only=bucket[start]>>2;
                    if(count[only]==capacity[only] || cost+extra+count[only]>bound)ok=0;
                }
            }
            if(ok)search(depth+1,cost+extra,changed||id!=source[cell]);
            for(int t=0;t<degree[cell];t++)
                key[neighbours[cell][t]]-=delta[id][change[cell][t]];
            count[p]--;
            if(accepted||nodes>=limit||cost+extra>bound)return;
        }
    }
}

static int cell_at(int y,int x,int mode){
    if(mode&1){int tmp=x;x=y;y=tmp;}
    if(mode&2)x=15-x;
    if(mode&4)y=15-y;
    return y*16+x;
}
static void patch(int w,int h,int mode,int shift,int top,int diagonal){
    int rank[N]={0};
    n=0;
    for(int s=0;s<(diagonal?w+h-1:w*h);s++){
        int lo=diagonal?0:s/w,hi=diagonal?h:lo+1;
        for(int y=lo;y<hi;y++){
            int x=diagonal?s-y:s%w;
            if(x<0||x>=w)continue;
            int i=cell_at(top+y,shift+x,mode);
            if(!fixed[i]){order[n++]=i;rank[i]=n;}
        }
    }
    int cost=0;
    memset(count,0,sizeof count);
    for(int i=0;i<N;i++)if(!rank[i]){
        board[i]=source[i];cost+=count[board[i]>>2]++;
    }
    for(int z=0;z<n;z++){
        int i=order[z];degree[i]=0;key[i]=ANY;
        for(int d=0;d<4;d++){
            int v=i+step[d];
            if(v<0||v>=N||(d==1&&i%16==15)||(d==3&&i%16==0))key[i]-=23*stride[d];
            else if(!rank[v])key[i]+=delta[board[v]][(d+2)%4];
            else if(rank[v]>rank[i]){
                int t=degree[i]++;
                neighbours[i][t]=v;change[i][t]=d;
            }
        }
    }
    if(cost<=bound)search(0,cost,0);
    else nodes++;
}

int main(int argc,char **argv){
    if(argc!=4 && argc!=5)return 2;
    stream=argc==5;
    FILE *f=fopen(argv[1],"r");if(!f)return 2;
    index_tiles(f);fclose(f);
    rng=(uint32_t)strtoul(argv[2],NULL,10);if(!rng)rng=1;
    long long budget=atoll(argv[3]);
    const int clues[]={135,210,45,34,221};
    for(int i=0;i<N;i++){
        if(scanf("%d",source+i)!=1||source[i]<0||source[i]>=1024)return 3;
        capacity[i]=2;
        if(source[i]<16)fixed[i]=1;
    }
    for(int i=0;i<5;i++){
        fixed[clues[i]]=1;capacity[source[clues[i]]>>2]=1;
    }
    record=0;
    for(int i=0;i<N;i++)record+=count[source[i]>>2]++;
    memcpy(best,source,sizeof best);
    int rounds=0,last=0;
    current=record;
    while(nodes<budget&&record){
        // Explore adjacent plateaus, but always retain the strict incumbent.
        if(rounds-last>120){
            memcpy(source,best,sizeof best);current=record;last=rounds;
        }
        walking=random32()%12==0;
        accepted=0;
        bound=current+(walking&&current<record+2);
        int w=4+random32()%13,h=2+random32()%8;
        int shift=(random32()%3)?16-w:random32()%(17-w);
        long long cap=2000LL<<(random32()%9);
        limit=nodes+cap<budget?nodes+cap:budget;
        int mode=random32()%8;
        int top=random32()%4?16-h:random32()%(17-h);
        int before=record;
        patch(w,h,mode,shift,top,random32()%2);
        if(record<before)last=rounds;
        rounds++;
    }
    if(stream){printf("END %lld %d %d\n",nodes,rounds,record);return 0;}
    printf("%lld %d %d\n",nodes,rounds,record);
    for(int i=0;i<N;i++)printf("%d ",best[i]);
    return 0;
}
