export type ErrorCode =
  | "validation_failed"
  | "unauthorized"
  | "not_found"
  | "conflict"
  | "internal_error";

/** An error that the API answers with its own status and code (docs/api-design.md). */
export class ApiError extends Error {
  readonly status: 400 | 401 | 404 | 409 | 500;
  readonly code: ErrorCode;

  constructor(status: ApiError["status"], code: ErrorCode, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const JSON_TYPE = "application/json; charset=utf-8";

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": JSON_TYPE },
  });
}

export function errorResponse(error: ApiError): Response {
  return jsonResponse(
    { error: { code: error.code, message: error.message } },
    error.status,
  );
}

export const notFound = (): ApiError =>
  new ApiError(404, "not_found", "not found");

export const runNotInProgress = (): ApiError =>
  new ApiError(409, "conflict", "the run does not exist or is not in progress");
