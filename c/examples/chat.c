/* CAV Runtime from C: make a model ready and stream its answer.
 *
 *   chat_c <data dir> [model] [prompt]
 *
 * With no model, prints the runtime's version and what it found on this machine.
 * SPDX-License-Identifier: Apache-2.0
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "cavs_mesh.h"

static int on_text(const char *text, void *user) {
  (void)user;
  fputs(text, stdout);
  fflush(stdout);
  return 1;
}

static int fail(char *err) {
  fprintf(stderr, "error: %s\n", err ? err : "unknown");
  cavs_mesh_free_string(err);
  return 1;
}

/* A JSON string literal of `s` (quotes, backslashes and control characters escaped). */
static char *quote(const char *s) {
  size_t n = strlen(s);
  char *out = malloc(n * 6 + 3), *p = out;
  *p++ = '"';
  for (; *s; s++) {
    unsigned char c = (unsigned char)*s;
    if (c == '"' || c == '\\') {
      *p++ = '\\';
      *p++ = (char)c;
    } else if (c < 0x20) {
      p += sprintf(p, "\\u%04x", c);
    } else {
      *p++ = (char)c;
    }
  }
  *p++ = '"';
  *p = 0;
  return out;
}

int main(int argc, char **argv) {
  if (argc < 2) {
    fprintf(stderr, "usage: %s <data dir> [model] [prompt]\n", argv[0]);
    return 2;
  }
  const char *model = argc > 2 ? argv[2] : NULL;
  const char *prompt = argc > 3 ? argv[3] : "Say hello.";
  char *dir = quote(argv[1]);
  char config[4096];
  /* An empty folder as the source: models come from the catalog. */
  char *source_path = malloc(strlen(argv[1]) + 8);
  sprintf(source_path, "%s/source", argv[1]);
  char *source = quote(source_path);
  snprintf(config, sizeof config,
           "{\"data_dir\": %s, \"source\": %s, "
           "\"catalog\": \"https://cavchat-api.bitlakelab.com/v1/models/catalog\"}",
           dir, source);

  printf("runtime %s\n", cavs_mesh_version());
  char *err = NULL;
  CavsMesh *mesh = cavs_mesh_open(config, &err);
  if (!mesh) return fail(err);

  char *info = cavs_mesh_device_info(mesh, &err);
  if (!info) return fail(err);
  printf("device: %.200s\n", info);
  cavs_mesh_free_string(info);

  if (model) {
    char *ready = cavs_mesh_ensure_progress(mesh, model, "{}", NULL, NULL, &err);
    if (!ready) return fail(err);
    printf("ready: %s\n", ready);
    cavs_mesh_free_string(ready);

    char *text = quote(prompt);
    char *request = malloc(strlen(text) + 128);
    sprintf(request, "{\"messages\": [{\"role\": \"user\", \"content\": %s}], \"max_tokens\": 32}", text);
    char *response = cavs_mesh_chat_stream(mesh, model, request, on_text, NULL, &err);
    printf("\n");
    if (!response) return fail(err);
    cavs_mesh_free_string(response);
    free(request);
    free(text);
  }

  cavs_mesh_close(mesh);
  free(dir);
  free(source);
  free(source_path);
  return 0;
}
