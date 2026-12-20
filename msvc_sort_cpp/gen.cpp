#include <algorithm>
#include <cstdio>
#include <string>
#include <vector>
using namespace std;

struct Item { int key; int id; };
static bool lessItem(const Item& a, const Item& b) { return a.key < b.key; }

static unsigned seed = 987654321u;
static unsigned rnd() { seed = seed * 1103515245u + 12345u; return seed >> 16; }

static void dump(const char* name, vector<Item> v) {
    sort(v.begin(), v.end(), lessItem);
    printf("%s\n", name);
    for (const auto& item : v) printf("%d ", item.id);
    printf("\n");
}

int main() {
    // tie-heavy random keys, lengths across the MSVC thresholds:
    // 32/33 (insertion boundary), 41 (ninther boundary), 100, 1000, 5000
    for (int len : {1, 31, 32, 33, 41, 100, 1000, 5000}) {
        vector<Item> v;
        char name[32];
        sprintf_s(name, "random_%d", len);
        for (int i = 0; i < len; ++i) v.push_back({(int)(rnd() % 50), i});
        dump(name, v);
    }
    // already sorted: drives the ideal counter to the heap sort fallback
    for (int len : {33, 41, 100, 1000, 5000}) {
        vector<Item> v;
        char name[32];
        sprintf_s(name, "sorted_%d", len);
        for (int i = 0; i < len; ++i) v.push_back({i / 7, i});
        dump(name, v);
    }
    // organ pipe: adversarial middle-heavy partitioning
    {
        vector<Item> v;
        for (int i = 0; i < 2000; ++i) v.push_back({1000 - (i - 1000 < 0 ? 1000 - i : i - 1000), i});
        dump("organ_2000", v);
    }
    // few distinct keys only: maximal tie runs
    {
        vector<Item> v;
        for (int i = 0; i < 777; ++i) v.push_back({(int)(i % 3), i});
        dump("three_keys_777", v);
    }
    return 0;
}
