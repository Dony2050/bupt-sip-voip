# pjproject 2.18 / bd4a7189. Build one adjusted translation unit out of
# tree, leaving the pinned SDK checkout and installed ABI untouched.
#
# on_ice_complete() writes a provisional media slot. With two media and
# multiple local candidates its cached RTP address can differ from the
# nominated address after a successful UPDATE. The 2.18 second condition
# then schedules another offer on *every* answer, even without an ICE
# restart. Apply the existing "already sent" guard to both triggers.
# pjsua_media.c resets it on each new ICE negotiation. Codec locking,
# user re-INVITEs and transactions that failed to send remain independent.
function(bupt_pj_ice_update)
    get_target_property(src_dir pjsua-lib SOURCE_DIR)
    set(src "${src_dir}/src/pjsua-lib/pjsua_call.c")
    set(out "${CMAKE_CURRENT_BINARY_DIR}/bupt_pjsua_call.c")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${src}")
    file(READ "${src}" code)
    set(before [=[if ((cfg->ice_always_update && !call->reinv_ice_sent) ||
                pj_sockaddr_cmp(&tpinfo.sock_info.rtp_addr_name,
                                &call_med->rtp_addr))]=])
    set(after [=[if (!call->reinv_ice_sent &&
                (cfg->ice_always_update ||
                 pj_sockaddr_cmp(&tpinfo.sock_info.rtp_addr_name,
                                 &call_med->rtp_addr)))]=])
    string(FIND "${code}" "${before}" offset)
    if(offset LESS 0)
        message(FATAL_ERROR "Unexpected ICE update logic. Review the pjproject 2.18 patch.")
    endif()
    string(REPLACE "${before}" "${after}" patched "${code}")
    file(CONFIGURE OUTPUT "${out}" CONTENT "@patched@" @ONLY)
    set_source_files_properties("${src}" TARGET_DIRECTORY pjsua-lib PROPERTIES HEADER_FILE_ONLY TRUE)
    target_sources(pjsua-lib PRIVATE "${out}")
    message(STATUS "BUPT: guard automatic UPDATE once per completed ICE negotiation")
endfunction()

cmake_language(DEFER CALL bupt_pj_ice_update)

# LocalDualSession starts its child with inherited standard I/O while the
# previous P2P transport is still live. The child must never keep that
# transport bound after PJSUA shuts down. Set the flag at socket creation,
# including for sockets created on PJSIP worker threads.
function(bupt_private_winsock_handles)
    get_target_property(src_dir pjlib SOURCE_DIR)
    set(src "${src_dir}/src/pj/sock_bsd.c")
    set(out "${CMAKE_CURRENT_BINARY_DIR}/bupt_sock_bsd.c")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${src}")
    file(READ "${src}" code)
    set(before "*sock = WSASocket(af, type, proto, NULL, 0, WSA_FLAG_OVERLAPPED);")
    # Some Windows SDK headers hide the flag at pjlib's legacy _WIN32_WINNT.
    # Our Qt 6 desktop builds target Windows 10 or later.
    set(after [=[#ifndef WSA_FLAG_NO_HANDLE_INHERIT
#define WSA_FLAG_NO_HANDLE_INHERIT 0x80
#endif
    *sock = WSASocket(af, type, proto, NULL, 0,
                      WSA_FLAG_OVERLAPPED | WSA_FLAG_NO_HANDLE_INHERIT);]=])
    string(FIND "${code}" "${before}" offset)
    if(offset LESS 0)
        message(FATAL_ERROR "Unexpected Winsock initialization in pjproject 2.18")
    endif()
    string(REPLACE "${before}" "${after}" patched "${code}")
    file(CONFIGURE OUTPUT "${out}" CONTENT "@patched@" @ONLY)
    set_source_files_properties("${src}" TARGET_DIRECTORY pjlib PROPERTIES HEADER_FILE_ONLY TRUE)
    target_sources(pjlib PRIVATE "${out}")
    message(STATUS "BUPT: keep Winsock handles private to each desktop client")
endfunction()

if(WIN32)
    cmake_language(DEFER CALL bupt_private_winsock_handles)
endif()

# R3: reliable TURN uses a single STUN request. Allow TCP to recover packet
# loss during allocation without changing the UDP retransmission schedule.
function(bupt_reliable_turn_timeout)
    get_target_property(src_dir pjnath SOURCE_DIR)
    set(src "${src_dir}/src/pjnath/stun_transaction.c")
    set(out "${CMAKE_CURRENT_BINARY_DIR}/bupt_stun_transaction.c")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${src}")
    file(READ "${src}" code)
    set(before "timeout = tsx->rto_msec * 16;")
    string(FIND "${code}" "${before}" offset)
    if(offset LESS 0)
        message(FATAL_ERROR "Unexpected STUN transaction logic. Review the pjproject 2.18 patch.")
    endif()
    string(REPLACE "${before}" "${before}\n        if (timeout < 15000) timeout = 15000;" patched "${code}")
    file(CONFIGURE OUTPUT "${out}" CONTENT "@patched@" @ONLY)
    set_source_files_properties("${src}" TARGET_DIRECTORY pjnath PROPERTIES HEADER_FILE_ONLY TRUE)
    target_sources(pjnath PRIVATE "${out}")
endfunction()

cmake_language(DEFER CALL bupt_reliable_turn_timeout)
