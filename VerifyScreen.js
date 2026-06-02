import React, { useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet, ActivityIndicator, Alert, Keyboard } from 'react-native';

// Lee la IP desde las variables de entorno para no tener que recompilar si la red cambia
const API_URL = process.env.EXPO_PUBLIC_API_URL || 'http://192.168.3.18:5000/api/verificar';

export default function VerifyScreen() {
  const [placa, setPlaca] = useState('');
  const [loading, setLoading] = useState(false);
  const [resultado, setResultado] = useState(null);

  const verificarPlaca = async () => {
    if (!placa) {
      Alert.alert('Atención', 'Ingresa una placa');
      return;
    }

    Keyboard.dismiss();
    setLoading(true);
    setResultado(null);

    try {
      const response = await fetch(API_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ placa: placa }),
      });

      const data = await response.json();
      setResultado(data);
    } catch (error) {
      Alert.alert('Error de conexión', 'No se pudo conectar al servidor. Verifica que tu PC y el celular estén en el mismo WiFi y la IP sea correcta.');
      console.error(error);
    } finally {
      setLoading(false);
    }
  };

  // Función para determinar los colores del resultado según Flask
  const getCardStyle = (status) => {
    switch (status) {
      case 'success': return styles.cardSuccess;
      case 'warning': return styles.cardWarning;
      case 'denied': return styles.cardError;
      default: return styles.cardError;
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.title}>ALPR Checador</Text>
      <Text style={styles.subtitle}>Ingresa la placa para comprobar el acceso</Text>

      <TextInput
        style={styles.input}
        placeholder="Ej. AAA123"
        value={placa}
        onChangeText={setPlaca}
        autoCapitalize="characters"
        maxLength={10}
      />

      <TouchableOpacity style={styles.button} onPress={verificarPlaca} disabled={loading}>
        {loading ? (
          <ActivityIndicator color="#fff" />
        ) : (
          <Text style={styles.buttonText}>VERIFICAR VEHÍCULO</Text>
        )}
      </TouchableOpacity>

      {resultado && (
        <View style={[styles.resultCard, getCardStyle(resultado.status)]}>
          <Text style={styles.resultTitle}>{resultado.mensaje}</Text>
          {resultado.tipo ? <Text style={styles.resultSubtitle}>{resultado.tipo}</Text> : null}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 20, backgroundColor: '#f0f2f5', alignItems: 'center' },
  title: { fontSize: 24, fontWeight: 'bold', color: '#004990', marginTop: 20 },
  subtitle: { fontSize: 14, color: '#666', marginBottom: 30, textAlign: 'center' },
  input: { 
    width: '100%', 
    height: 60, 
    backgroundColor: '#fff', 
    borderRadius: 10, 
    paddingHorizontal: 20, 
    fontSize: 22, 
    borderWidth: 1, 
    borderColor: '#ddd', 
    marginBottom: 20, 
    textAlign: 'center',
    fontWeight: 'bold'
  },
  button: { width: '100%', height: 55, backgroundColor: '#009F40', borderRadius: 10, alignItems: 'center', justifyContent: 'center' },
  buttonText: { color: '#fff', fontSize: 18, fontWeight: 'bold' },
  
  resultCard: { width: '100%', marginTop: 30, padding: 20, borderRadius: 10, alignItems: 'center', borderWidth: 1 },
  cardSuccess: { backgroundColor: '#d4edda', borderColor: '#c3e6cb' },
  cardWarning: { backgroundColor: '#fff3cd', borderColor: '#ffeeba' },
  cardError: { backgroundColor: '#f8d7da', borderColor: '#f5c6cb' },
  
  resultTitle: { fontSize: 22, fontWeight: 'bold', marginBottom: 8, textAlign: 'center', color: '#333' },
  resultSubtitle: { fontSize: 16, color: '#555', textAlign: 'center' }
});