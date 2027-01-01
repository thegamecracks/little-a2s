# hyper-h2 architecture reference

Source: [python-hyper/h2](https://github.com/python-hyper/h2), commit `96ecb08`
(2026-12-31). Paths are relative to the repository root under `src/h2/`. This is
a snapshot of the architecture; verify upstream if exact method details matter.

hyper-h2 is a synchronous, I/O-free HTTP/2 protocol engine. It turns inbound
bytes into events and application method calls into outbound bytes. Callers own
the transport, event loop, and flow-control scheduling.

## Module and class layout

- `connection.py` — public `H2Connection` facade plus `H2ConnectionStateMachine`
  (`ConnectionState`, `ConnectionInputs`). Owns settings, HPACK
  `Encoder`/`Decoder`, the stream table, inbound `FrameBuffer`, outbound byte
  buffer, and the connection flow-control window.
- `stream.py` — per-stream `H2Stream` and `H2StreamStateMachine` (`StreamState`,
  `StreamInputs`, `StreamClosedBy`). Builds and receives stream frames,
  validates headers/content length, and tracks per-stream flow-control windows.
- `frame_buffer.py` — `FrameBuffer` parses buffered bytes into hyperframe
  `Frame` objects. Handles the client preface, frame-size validation, and
  reassembly of fragmented header blocks (`HEADERS`/`PUSH_PROMISE` plus
  `CONTINUATION`).
- `events.py` — inbound/outbound event dataclasses such as `RequestReceived`,
  `ResponseReceived`, `DataReceived`, `WindowUpdated`, `RemoteSettingsChanged`,
  `PingReceived`, `StreamEnded`, `StreamReset`, and `ConnectionTerminated`.
  Internal `_HeadersSent` subclasses track outbound state.
- `config.py` — `H2Configuration` for client/server role, header
  validation/encoding, and frame-size behavior.
- `settings.py` — `Settings` mapping, `SettingCodes`, and `ChangedSetting`.
- `windows.py` — `WindowManager` for inbound flow-control accounting and
  deciding when to emit `WINDOW_UPDATE`.
- `utilities.py`, `errors.py`, `exceptions.py` — header validation, HTTP/2 error
  codes, and the `ProtocolError` hierarchy.

## How the objects inter-operate

### Inbound bytes to events

1. The caller passes arbitrary chunks to
   `H2Connection.receive_data(data) -> list[Event]`.
2. `FrameBuffer.add_data()` appends bytes; iterating the buffer yields complete
   frames. `_update_header_buffer()` enforces contiguous `CONTINUATION`
   sequences and merges header fragments.
3. `H2Connection._receive_frame()` checks connection state, validates
   reserved-stream rules, and dispatches by frame class through
   `_frame_dispatch_table` to connection handlers such as
   `_receive_headers_frame`, `_receive_data_frame`, and
   `_receive_settings_frame`.
4. Connection handlers advance `H2ConnectionStateMachine` with
   `process_input(ConnectionInputs.*)`. Stream-level frames delegate to
   `H2Stream.receive_*()`, which advances `H2StreamStateMachine` and creates
   events.
5. Frames that must be sent in response (for example `SETTINGS` ACK,
   `WINDOW_UPDATE`, `RST_STREAM`, `GOAWAY`) are queued through
   `_prepare_for_sending()` into `_data_to_send`.
6. `receive_data()` returns the accumulated events. On `ProtocolError`,
   `_terminate_connection()` queues a `GOAWAY` before re-raising.

### Application commands to outbound bytes

1. The caller invokes `H2Connection` command methods such as
   `initiate_connection()`, `send_headers()`, `send_data()`, `end_stream()`,
   `push_stream()`, `reset_stream()`, `ping()`, `close_connection()`,
   `update_settings()`, `increment_flow_control_window()`, and
   `acknowledge_received_data()`.
2. Methods validate connection and stream state, delegate to `H2Stream.send_*()`
   or state-machine transitions, and queue serialized frames.
   `_prepare_for_sending()` calls
   `Frame.serialize(max_size=self.max_outbound_frame_size)` and appends to
   `_data_to_send`.
3. The caller drains wire bytes with
   `data_to_send(amount: int | None = None) -> bytes`. This is non-blocking and
   analogous to a transport read from an internal buffer.
   `clear_outbound_data_buffer()` discards pending bytes.

### Flow control stays with the caller

Inbound flow control is decoupled from application processing. `WindowManager`
tracks consumed bytes as `DATA` arrives. The application later calls
`acknowledge_received_data(acknowledged_size, stream_id)`, and
`WindowManager.process_bytes()` decides whether to queue `WINDOW_UPDATE` frames
based on thresholds and window state.

Outbound flow control is explicit as well. `send_data()` rejects payloads larger
than `local_flow_control_window()` or the maximum frame size instead of
splitting or buffering application data. Outbound windows decrease on send and
increase on received `WINDOW_UPDATE` or `SETTINGS` changes; the core emits
`WindowUpdated` events so the caller knows when capacity is available.

## Public byte/event boundary

| Direction | Entry point | Behavior |
| --- | --- | --- |
| Inbound bytes | `H2Connection.receive_data(data) -> list[Event]` | Sole inbound byte entry point; returns complete events synchronously, no callbacks |
| Outbound commands | `H2Connection.send_*()` and related methods | Validate state and queue serialized frames; return `None` |
| Outbound bytes | `H2Connection.data_to_send(amount=None) -> bytes` | Drains pending bytes without blocking |
| Introspection | `open_inbound_streams`, `open_outbound_streams`, `local_flow_control_window()`, `remote_flow_control_window()`, `get_next_available_stream_id()`, `is_in_graceful_shutdown` | Lets callers make flow-control and scheduling decisions |

The caller must call `initiate_connection()` at connection start and pump
`data_to_send()` after inbound processing or application commands.

## What keeps I/O and async flow control out

- **No transport ownership.** `H2Connection` never creates, reads, or writes
  sockets or files. Inbound bytes live in `FrameBuffer._data`; outbound bytes
  live in `H2Connection._data_to_send`.
- **No blocking or async primitives.** Every public method is synchronous and
  returns immediately. `receive_data()` returns only events that can be
  completed from the supplied bytes; `data_to_send()` returns whatever is
  currently buffered.
- **No scheduling or callbacks.** The engine does not await futures, invoke user
  callbacks, or spawn work. The caller controls backpressure by choosing when to
  read, invoke commands, and drain output.
- **Flow control is an explicit protocol exchange.** Consumption is reported
  later through `acknowledge_received_data()`, and outbound capacity is checked
  by the caller rather than awaited inside the core.
- **Isolated parsing and state machines.** Parsing lives in `FrameBuffer` (using
  hyperframe), header coding in hpack, and protocol state in the connection and
  stream state machines. Connection methods validate and delegate instead of
  touching I/O.
- **Errors mark protocol failure, not transport failure.** Protocol violations
  raise typed errors and may queue `GOAWAY`. The adapter decides how to send the
  queued bytes and when to close the transport.

## Key entry points

- `H2Connection.__init__`, `receive_data`, `_receive_frame`,
  `_prepare_for_sending`, `data_to_send`, `send_headers`, `send_data`,
  `acknowledge_received_data`
- `H2Stream` receive/send methods and `H2StreamStateMachine`
- `FrameBuffer` parsing and `CONTINUATION` reassembly
- `WindowManager` and the event types in `events.py`
