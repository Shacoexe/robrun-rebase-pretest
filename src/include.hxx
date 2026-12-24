#pragma once
#include <iostream>
#include <windows.h>
#include <filesystem>
#include <string>
#include <fstream>
#include <vector>

namespace mapper
{
	inline bool logs_enabled = true;
	// Session 3d: when set, MAPPER_LOG also appends here (flushed per line),
	// so scan evidence survives a kernel crash / lost stdout pipe buffer.
	inline std::ofstream* scan_log_file = nullptr;
}

#define MAPPER_LOG( expr ) \
	do { \
		if ( mapper::logs_enabled ) \
			std::cout expr; \
		if ( mapper::scan_log_file && mapper::scan_log_file->is_open( ) ) \
			( *mapper::scan_log_file ) expr << std::flush; \
	} while ( 0 )

#include <protection/sk_crypt.hxx>

#include <nt/nt.hxx>
#include <resource/resource.hxx>

#include <framework/util/util.hxx>
#include <framework/portable_executable/portable_executable.hxx>
#include <intel/service/service.hxx>
#include <intel/driver/driver.hxx>
#include <framework/mapper/mapper.hxx>
