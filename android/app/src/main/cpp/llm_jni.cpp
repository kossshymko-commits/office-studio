// Мост между приложением и llama.cpp: загрузка модели прямо из APK и генерация текста.
#include <jni.h>
#include <android/log.h>
#include <atomic>
#include <cstdio>
#include <string>
#include <vector>
#include <unistd.h>

#include "llama.h"
#include "common.h"
#include "sampling.h"

#define TAG "osllm"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, TAG, __VA_ARGS__)

namespace {

struct Engine {
    llama_model   * model = nullptr;
    llama_context * ctx   = nullptr;
    int n_ctx = 4096;
    std::atomic<bool> abort{false};
};

constexpr int BATCH = 256;

bool abort_cb(void * data) {
    auto * e = static_cast<Engine *>(data);
    return e->abort.load();
}

void log_cb(ggml_log_level level, const char * text, void *) {
    if (level >= GGML_LOG_LEVEL_WARN) __android_log_print(ANDROID_LOG_WARN, TAG, "%s", text);
}

bool valid_utf8(const std::string & s) {
    const unsigned char * b = (const unsigned char *) s.c_str();
    while (*b) {
        int n;
        if ((*b & 0x80) == 0) n = 1;
        else if ((*b & 0xE0) == 0xC0) n = 2;
        else if ((*b & 0xF0) == 0xE0) n = 3;
        else if ((*b & 0xF8) == 0xF0) n = 4;
        else return false;
        b++;
        for (int i = 1; i < n; i++) { if ((*b & 0xC0) != 0x80) return false; b++; }
    }
    return true;
}

jstring to_jstring(JNIEnv * env, const std::string & s) {
    // NewStringUTF требует «модифицированный UTF-8»; переводим через байты и String(bytes, UTF-8)
    jbyteArray arr = env->NewByteArray((jsize) s.size());
    env->SetByteArrayRegion(arr, 0, (jsize) s.size(), (const jbyte *) s.data());
    jclass strCls = env->FindClass("java/lang/String");
    jmethodID ctor = env->GetMethodID(strCls, "<init>", "([BLjava/lang/String;)V");
    jstring enc = env->NewStringUTF("UTF-8");
    auto * res = (jstring) env->NewObject(strCls, ctor, arr, enc);
    env->DeleteLocalRef(arr); env->DeleteLocalRef(enc); env->DeleteLocalRef(strCls);
    return res;
}

std::string from_jstring(JNIEnv * env, jstring js) {
    jclass strCls = env->GetObjectClass(js);
    jmethodID getBytes = env->GetMethodID(strCls, "getBytes", "(Ljava/lang/String;)[B");
    jstring enc = env->NewStringUTF("UTF-8");
    auto * arr = (jbyteArray) env->CallObjectMethod(js, getBytes, enc);
    jsize len = env->GetArrayLength(arr);
    std::string out((size_t) len, '\0');
    env->GetByteArrayRegion(arr, 0, len, (jbyte *) out.data());
    env->DeleteLocalRef(arr); env->DeleteLocalRef(enc); env->DeleteLocalRef(strCls);
    return out;
}

} // namespace

extern "C" {

JNIEXPORT void JNICALL
Java_ru_officestudio_app_ai_LlamaNative_init(JNIEnv *, jobject) {
    llama_log_set(log_cb, nullptr);
    llama_backend_init();
}

JNIEXPORT jstring JNICALL
Java_ru_officestudio_app_ai_LlamaNative_systemInfo(JNIEnv * env, jobject) {
    return env->NewStringUTF(llama_print_system_info());
}

/** Загрузить модель из файла path, начиная со смещения offset (модель может лежать внутри APK). */
JNIEXPORT jlong JNICALL
Java_ru_officestudio_app_ai_LlamaNative_load(JNIEnv * env, jobject, jstring jpath, jlong offset, jboolean mmap, jint nctx, jint nthreads) {
    std::string path = from_jstring(env, jpath);
    FILE * f = fopen(path.c_str(), "rb");
    if (!f) { LOGE("cannot open %s", path.c_str()); return 0; }
    if (fseeko(f, (off_t) offset, SEEK_SET) != 0) { fclose(f); LOGE("seek failed"); return 0; }
    llama_model_params mp = llama_model_default_params();
    mp.load_mode = mmap ? LLAMA_LOAD_MODE_MMAP : LLAMA_LOAD_MODE_NONE;
    mp.load_mtp = false;
    llama_model * model = nullptr;
    try {
        model = llama_model_load_from_file_ptr(f, mp);
    } catch (...) { model = nullptr; }
    if (!model) { LOGE("model load failed (mmap=%d)", (int) mmap); fclose(f); return 0; }
    auto * e = new Engine();
    e->model = model;
    e->n_ctx = nctx;
    llama_context_params cp = llama_context_default_params();
    cp.n_ctx = (uint32_t) nctx;
    cp.n_batch = BATCH;
    cp.n_ubatch = BATCH;
    int th = nthreads > 0 ? nthreads : std::max(2, std::min(4, (int) sysconf(_SC_NPROCESSORS_ONLN) - 2));
    cp.n_threads = th;
    cp.n_threads_batch = th;
    cp.abort_callback = abort_cb;
    cp.abort_callback_data = e;
    e->ctx = llama_init_from_model(model, cp);
    if (!e->ctx) { LOGE("context init failed"); llama_model_free(model); delete e; return 0; }
    LOGI("model loaded, ctx=%d threads=%d", nctx, th);
    // файл нужен модели до выгрузки (mmap / чтение по запросу) — не закрываем
    return (jlong) e;
}

JNIEXPORT void JNICALL
Java_ru_officestudio_app_ai_LlamaNative_stop(JNIEnv *, jobject, jlong h) {
    if (h) ((Engine *) h)->abort.store(true);
}

/**
 * Сгенерировать ответ на готовый (уже оформленный) промпт.
 * sink.onToken(String): Boolean — вызывается на каждый кусочек текста; false — остановить.
 */
JNIEXPORT jstring JNICALL
Java_ru_officestudio_app_ai_LlamaNative_generate(JNIEnv * env, jobject, jlong h, jstring jprompt, jint maxTokens, jfloat temp, jstring jgrammar, jobject sink) {
    auto * e = (Engine *) h;
    if (!e) return env->NewStringUTF("");
    e->abort.store(false);
    std::string prompt = from_jstring(env, jprompt);
    std::string grammar = jgrammar ? from_jstring(env, jgrammar) : std::string();

    jmethodID onToken = nullptr;
    if (sink) {
        jclass sc = env->GetObjectClass(sink);
        onToken = env->GetMethodID(sc, "onToken", "(Ljava/lang/String;)Z");
        env->DeleteLocalRef(sc);
    }

    llama_memory_clear(llama_get_memory(e->ctx), true);
    const llama_vocab * vocab = llama_model_get_vocab(e->model);
    std::vector<llama_token> toks = common_tokenize(vocab, prompt, true, true);
    const int limit = e->n_ctx - std::max(64, (int) maxTokens) - 8;
    if ((int) toks.size() > limit && limit > 64) {
        // длинный текст: оставляем начало и конец
        std::vector<llama_token> cut(toks.begin(), toks.begin() + limit / 2);
        cut.insert(cut.end(), toks.end() - (limit - limit / 2), toks.end());
        toks.swap(cut);
    }

    common_batch batch(e->ctx);
    int pos = 0;
    for (size_t i = 0; i < toks.size(); i += BATCH) {
        batch.clear();
        size_t n = std::min((size_t) BATCH, toks.size() - i);
        for (size_t j = 0; j < n; j++) batch.add(toks[i + j], pos + (int) j, 0, i + j == toks.size() - 1);
        int rc = llama_process(e->ctx, LLAMA_PROCESS_TYPE_DECODE, batch.get());
        if (rc != 0) { LOGE("decode prompt failed %d", rc); return env->NewStringUTF(""); }
        pos += (int) n;
        if (e->abort.load()) return env->NewStringUTF("");
    }

    common_params_sampling sp;
    sp.temp = temp;
    sp.top_k = 20;
    sp.top_p = 0.8f;
    sp.min_p = 0.0f;
    sp.penalty_repeat = 1.05f;
    if (!grammar.empty()) sp.grammar = common_grammar(COMMON_GRAMMAR_TYPE_USER, grammar);
    common_sampler * smpl = common_sampler_init(e->model, sp);
    if (!smpl) { LOGE("sampler init failed"); return env->NewStringUTF(""); }

    std::string out, pending;
    for (int i = 0; i < maxTokens && pos < e->n_ctx - 1; i++) {
        if (e->abort.load()) break;
        llama_token t = common_sampler_sample(smpl, e->ctx, -1);
        common_sampler_accept(smpl, t, true);
        if (llama_vocab_is_eog(vocab, t)) break;
        pending += common_token_to_piece(vocab, t, false);
        if (valid_utf8(pending)) {
            out += pending;
            if (sink && onToken) {
                jstring js = to_jstring(env, pending);
                jboolean cont = env->CallBooleanMethod(sink, onToken, js);
                env->DeleteLocalRef(js);
                if (env->ExceptionCheck()) { env->ExceptionClear(); cont = JNI_FALSE; }
                if (!cont) { pending.clear(); break; }
            }
            pending.clear();
        }
        batch.clear();
        batch.add(t, pos, 0, true);
        if (llama_process(e->ctx, LLAMA_PROCESS_TYPE_DECODE, batch.get()) != 0) break;
        pos++;
    }
    common_sampler_free(smpl);
    return to_jstring(env, out);
}

JNIEXPORT void JNICALL
Java_ru_officestudio_app_ai_LlamaNative_free(JNIEnv *, jobject, jlong h) {
    auto * e = (Engine *) h;
    if (!e) return;
    if (e->ctx) llama_free(e->ctx);
    if (e->model) llama_model_free(e->model);
    delete e;
}

} // extern "C"
