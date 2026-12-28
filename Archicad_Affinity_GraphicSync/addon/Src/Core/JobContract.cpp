#include "JobContract.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <set>

namespace GraphicSync {

namespace {

bool IsHex (char c)
{
	return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
}

// Tamanho da sequência UTF-8 válida que começa em text[i], ou 0 se for inválida.
size_t Utf8SequenceLength (const std::string& text, size_t i)
{
	const auto byte = [&] (size_t k) -> unsigned { return k < text.size () ? static_cast<unsigned char> (text[k]) : 0u; };
	const auto isTail = [&] (size_t k) { return (byte (k) & 0xC0u) == 0x80u; };

	const unsigned first = byte (i);
	if (first < 0x80u)
		return 1;
	if (first >= 0xC2u && first <= 0xDFu)
		return isTail (i + 1) ? 2 : 0;
	if (first >= 0xE0u && first <= 0xEFu) {
		if (!isTail (i + 1) || !isTail (i + 2))
			return 0;
		if ((first == 0xE0u && byte (i + 1) < 0xA0u) || (first == 0xEDu && byte (i + 1) > 0x9Fu))
			return 0;
		return 3;
	}
	if (first >= 0xF0u && first <= 0xF4u) {
		if (!isTail (i + 1) || !isTail (i + 2) || !isTail (i + 3))
			return 0;
		if ((first == 0xF0u && byte (i + 1) < 0x90u) || (first == 0xF4u && byte (i + 1) > 0x8Fu))
			return 0;
		return 4;
	}
	return 0;
}

// Relativo, com '/', sem partes vazias, "." ou "..", sem '\' nem ':'.
bool IsSafeRelativePath (const std::string& path)
{
	if (path.empty () || path.find_first_of ("\\:") != std::string::npos)
		return false;
	size_t start = 0;
	while (start <= path.size ()) {
		const size_t end = std::min (path.find ('/', start), path.size ());
		const std::string part = path.substr (start, end - start);
		if (part.empty () || part == "." || part == "..")
			return false;
		start = end + 1;
	}
	return true;
}

std::string Quoted (const std::string& text)
{
	return "\"" + EscapeJson (text) + "\"";
}

}


std::string NormalizeGuid (const std::string& text)
{
	std::string guid = text;
	if (guid.size () == 38 && guid.front () == '{' && guid.back () == '}')
		guid = guid.substr (1, 36);
	if (guid.size () != 36)
		return {};

	bool allZero = true;
	for (size_t i = 0; i < guid.size (); ++i) {
		char& c = guid[i];
		if (c >= 'A' && c <= 'F')
			c = static_cast<char> (c - 'A' + 'a');
		if (i == 8 || i == 13 || i == 18 || i == 23) {
			if (c != '-')
				return {};
		} else {
			if (!IsHex (c))
				return {};
			allZero = allZero && c == '0';
		}
	}
	return allZero ? std::string () : guid;
}


std::string LayoutNameWithoutId (const std::string& name, const std::string& id)
{
	if (id.empty () || name.size () <= id.size () + 1 || name.compare (0, id.size (), id) != 0 || name[id.size ()] != ' ')
		return name;
	const size_t start = name.find_first_not_of (' ', id.size ());
	return start == std::string::npos ? name : name.substr (start);
}


std::string EscapeJson (const std::string& utf8)
{
	static const char Hex[] = "0123456789abcdef";

	std::string result;
	result.reserve (utf8.size () + 8);
	for (size_t i = 0; i < utf8.size ();) {
		const char c = utf8[i];
		const size_t length = Utf8SequenceLength (utf8, i);
		if (length == 0) {
			result += "\\ufffd";		// byte inválido: o JSON tem de continuar a ser UTF-8 válido
			++i;
			continue;
		}
		if (length > 1) {
			result.append (utf8, i, length);
			i += length;
			continue;
		}
		switch (c) {
			case '"':	result += "\\\"";	break;
			case '\\':	result += "\\\\";	break;
			case '\b':	result += "\\b";	break;
			case '\f':	result += "\\f";	break;
			case '\n':	result += "\\n";	break;
			case '\r':	result += "\\r";	break;
			case '\t':	result += "\\t";	break;
			default: {
				const unsigned value = static_cast<unsigned char> (c);
				if (value < 0x20u || value == 0x7Fu) {
					result += "\\u00";
					result += Hex[value >> 4];
					result += Hex[value & 0x0Fu];
				} else {
					result += c;
				}
			}
		}
		++i;
	}
	return result;
}


// Arredonda a 0,001 mm e escreve sempre com ponto decimal, qualquer que seja o idioma do sistema.
std::string FormatMillimetres (double value)
{
	const std::int64_t thousandths = static_cast<std::int64_t> (std::llround (value * 1000.0));
	const std::int64_t absolute = thousandths < 0 ? -thousandths : thousandths;

	std::string result = (thousandths < 0 ? "-" : "") + std::to_string (absolute / 1000);
	std::int64_t fraction = absolute % 1000;
	if (fraction != 0) {
		std::string digits = std::to_string (fraction);
		digits.insert (0, 3 - digits.size (), '0');
		while (digits.back () == '0')
			digits.pop_back ();
		result += "." + digits;
	}
	return result;
}


std::vector<std::string> ValidateJob (const Job& job)
{
	std::vector<std::string> problems;
	const auto require = [&] (bool condition, const std::string& problem) {
		if (!condition)
			problems.push_back (problem);
	};

	require (!NormalizeGuid (job.jobId).empty (), "job_id inválido");
	require (!job.projectId.empty (), "project_id vazio");
	require (!job.archicadVersion.empty (), "archicad_version vazio");
	require (!NormalizeGuid (job.publisherSetGuid).empty (), "publisher_set_guid inválido");
	require (!job.projectDirectory.empty (), "project_directory vazio");
	require (job.stagingDirectory == job.projectDirectory + "/.staging/" + job.jobId, "staging_directory não é <project_directory>/.staging/<job_id>");
	require (!job.publishedLayouts.empty (), "published_layouts vazio");

	std::set<std::string> layoutGuids;
	std::set<std::string> outputFiles;
	for (const PublishedLayout& layout : job.publishedLayouts) {
		const std::string label = "Layout '" + layout.sourceLayoutName + "': ";
		require (!NormalizeGuid (layout.sourceLayoutGuid).empty (), label + "source_layout_guid inválido");
		require (!NormalizeGuid (layout.publisherItemGuid).empty (), label + "publisher_item_guid inválido");
		require (std::isfinite (layout.pageWidthMm) && layout.pageWidthMm >= 0.001 && layout.pageWidthMm < 1.0e6, label + "largura da página inválida");
		require (std::isfinite (layout.pageHeightMm) && layout.pageHeightMm >= 0.001 && layout.pageHeightMm < 1.0e6, label + "altura da página inválida");
		require (IsSafeRelativePath (layout.outputFile), label + "output_file inválido");
		require (layoutGuids.insert (layout.sourceLayoutGuid).second, label + "source_layout_guid repetido");
		require (outputFiles.insert (layout.outputFile).second, label + "output_file repetido");
	}
	return problems;
}


std::string SerializeJob (const Job& job)
{
	std::string json;
	json += "{\n";
	json += "  \"protocol_version\": \"0.4\",\n";
	json += "  \"job_id\": " + Quoted (job.jobId) + ",\n";
	json += "  \"command\": \"process_published_layouts\",\n";
	json += "  \"project_id\": " + Quoted (job.projectId) + ",\n";
	json += "  \"archicad_version\": " + Quoted (job.archicadVersion) + ",\n";
	json += "  \"publisher_set_guid\": " + Quoted (job.publisherSetGuid) + ",\n";
	json += "  \"project_directory\": " + Quoted (job.projectDirectory) + ",\n";
	json += "  \"staging_directory\": " + Quoted (job.stagingDirectory) + ",\n";
	json += "  \"published_layouts\": [";
	for (size_t i = 0; i < job.publishedLayouts.size (); ++i) {
		const PublishedLayout& layout = job.publishedLayouts[i];
		json += i == 0 ? "\n" : ",\n";
		json += "    {\n";
		json += "      \"source_layout_guid\": " + Quoted (layout.sourceLayoutGuid) + ",\n";
		json += "      \"publisher_item_guid\": " + Quoted (layout.publisherItemGuid) + ",\n";
		json += "      \"source_layout_id\": " + Quoted (layout.sourceLayoutId) + ",\n";
		json += "      \"source_layout_name\": " + Quoted (layout.sourceLayoutName) + ",\n";
		json += "      \"page_width_mm\": " + FormatMillimetres (layout.pageWidthMm) + ",\n";
		json += "      \"page_height_mm\": " + FormatMillimetres (layout.pageHeightMm) + ",\n";
		json += "      \"output_file\": " + Quoted (layout.outputFile) + ",\n";
		json += "      \"drawings\": [";
		for (size_t k = 0; k < layout.drawings.size (); ++k) {
			const PlacedDrawing& drawing = layout.drawings[k];
			json += k == 0 ? "\n" : ",\n";
			json += "        { \"guid\": " + Quoted (drawing.guid) + ", \"name\": " + Quoted (drawing.name) + ", \"bounds_mm\": ["
				+ FormatMillimetres (drawing.left) + ", " + FormatMillimetres (drawing.top) + ", "
				+ FormatMillimetres (drawing.right) + ", " + FormatMillimetres (drawing.bottom) + "] }";
		}
		json += layout.drawings.empty () ? "]\n" : "\n      ]\n";
		json += "    }";
	}
	json += job.publishedLayouts.empty () ? "]\n" : "\n  ]\n";
	json += "}\n";
	return json;
}


ResolvedLayout ResolveLayout (const std::string& direct, const std::string& viaSource, const std::vector<std::string>& known)
{
	const std::string a = NormalizeGuid (direct);
	const std::string b = NormalizeGuid (viaSource);

	if (a.empty () && b.empty ())
		return { LayoutResolution::NotALayout, {} };
	if (!a.empty () && !b.empty () && a != b)
		return { LayoutResolution::Conflict, {} };

	const std::string& guid = a.empty () ? b : a;
	const bool isKnown = std::any_of (known.begin (), known.end (), [&] (const std::string& k) { return NormalizeGuid (k) == guid; });
	if (!isKnown)
		return { LayoutResolution::UnknownLayout, {} };
	return { LayoutResolution::Resolved, guid };
}

}
